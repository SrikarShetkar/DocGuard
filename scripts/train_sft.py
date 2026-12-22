"""Experimental text-grounded Qwen2.5-VL QLoRA SFT. GPU-only, assistant-only loss."""
import argparse,json
from pathlib import Path

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--data",required=True);p.add_argument("--output",required=True)
    p.add_argument("--model",default="Qwen/Qwen2.5-VL-7B-Instruct")
    p.add_argument("--epochs",type=float,default=1);p.add_argument("--max-length",type=int,default=4096)
    p.add_argument("--seed",type=int,default=42);p.add_argument("--learning-rate",type=float,default=2e-5)
    p.add_argument("--four-bit",action="store_true")
    a=p.parse_args()
    import torch
    from transformers import AutoProcessor,Qwen2_5_VLForConditionalGeneration,Trainer,TrainingArguments,BitsAndBytesConfig
    from peft import LoraConfig,get_peft_model,prepare_model_for_kbit_training
    if not torch.cuda.is_available(): raise RuntimeError("A compatible CUDA GPU is required")
    if torch.cuda.device_count()!=1: raise RuntimeError("This starter supports a single visible CUDA GPU; set CUDA_VISIBLE_DEVICES")
    dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    processor=AutoProcessor.from_pretrained(a.model); tok=processor.tokenizer
    kw=dict(torch_dtype=dtype,device_map={"":0})
    if a.four_bit: kw["quantization_config"]=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type="nf4",bnb_4bit_compute_dtype=dtype)
    model=Qwen2_5_VLForConditionalGeneration.from_pretrained(a.model,**kw)
    if a.four_bit:model=prepare_model_for_kbit_training(model,use_gradient_checkpointing=True)
    model=get_peft_model(model,LoraConfig(r=16,lora_alpha=32,lora_dropout=.05,target_modules=["q_proj","k_proj","v_proj","o_proj"],task_type="CAUSAL_LM"))
    model.config.use_cache=False
    model.enable_input_require_grads()
    def encode(messages):
        if [m["role"] for m in messages]!=["system","user","assistant"]: raise ValueError("Expected system/user/assistant")
        prefix=tok.apply_chat_template(messages[:2],tokenize=True,add_generation_prompt=True)
        whole=tok.apply_chat_template(messages,tokenize=True,add_generation_prompt=False)
        if whole[:len(prefix)]!=prefix: raise ValueError("Chat template prefix mismatch; inspect tokenizer before training")
        if len(whole)>a.max_length: return None
        return {"input_ids":whole,"labels":[-100]*len(prefix)+whole[len(prefix):]}
    splits={"train":[],"validation":[]}; skipped=0
    for line in Path(a.data).open(encoding="utf-8"):
        row=json.loads(line)
        if row["split"] not in splits: continue
        item=encode(row["messages"])
        if item:splits[row["split"]].append(item)
        else:skipped+=1
    if not all(splits.values()): raise ValueError("Both train and validation splits must contain usable examples")
    print({"train":len(splits["train"]),"validation":len(splits["validation"]),"overlength_skipped":skipped})
    def collate(rows):
        length=max(len(r["input_ids"]) for r in rows)
        ids=[];labels=[];mask=[]
        for r in rows:
            n=len(r["input_ids"]);pad=length-n
            ids.append(r["input_ids"]+[tok.pad_token_id]*pad);labels.append(r["labels"]+[-100]*pad);mask.append([1]*n+[0]*pad)
        return {k:torch.tensor(v,dtype=torch.long) for k,v in dict(input_ids=ids,labels=labels,attention_mask=mask).items()}
    args=TrainingArguments(output_dir=a.output,num_train_epochs=a.epochs,per_device_train_batch_size=1,per_device_eval_batch_size=1,gradient_accumulation_steps=8,gradient_checkpointing=True,learning_rate=a.learning_rate,logging_steps=10,eval_strategy="epoch",save_strategy="epoch",bf16=dtype==torch.bfloat16,fp16=dtype==torch.float16,report_to="none",remove_unused_columns=False,seed=a.seed)
    trainer=Trainer(model=model,args=args,train_dataset=splits["train"],eval_dataset=splits["validation"],data_collator=collate)
    trainer.train();model.save_pretrained(a.output);processor.save_pretrained(a.output)
if __name__=="__main__": main()
