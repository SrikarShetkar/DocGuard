"""Optional local Qwen proposal backend; not loaded without explicit opt-in."""
import json
from .prompt import SYSTEM, make_prompt

class QwenProposalModel:
    def __init__(self, model_id="Qwen/Qwen2.5-VL-7B-Instruct", adapter=None, four_bit=False, max_input_tokens=8192, max_new_tokens=2048):
        try:
            import torch
            from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration, BitsAndBytesConfig
        except ImportError as exc:
            raise RuntimeError("Install the model extra and compatible CUDA/PyTorch first.") from exc
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA GPU required for the optional Qwen backend.")
        kw={"torch_dtype":torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16,"device_map":"auto"}
        if four_bit:
            kw["quantization_config"]=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type="nf4",bnb_4bit_compute_dtype=kw["torch_dtype"])
        self.processor=AutoProcessor.from_pretrained(model_id)
        self.model=Qwen2_5_VLForConditionalGeneration.from_pretrained(model_id,**kw)
        if adapter:
            from peft import PeftModel
            self.model=PeftModel.from_pretrained(self.model,adapter)
        self.model.eval()
        self.max_input_tokens=max_input_tokens; self.max_new_tokens=max_new_tokens
    def propose(self,doc,fields):
        import torch
        # Text-grounded first stage: PDF parser/OCR supplies indexed lines.
        # Chunk fields, but never silently truncate the document.
        out={}
        for i in range(0,len(fields),8):
            subset=fields[i:i+8]
            msgs=[{"role":"system","content":SYSTEM},{"role":"user","content":make_prompt(doc.lines,subset)}]
            text=self.processor.apply_chat_template(msgs,tokenize=False,add_generation_prompt=True)
            inputs=self.processor(text=[text],return_tensors="pt").to(self.model.device)
            if inputs["input_ids"].shape[-1]>self.max_input_tokens: continue
            with torch.inference_mode():
                generated=self.model.generate(**inputs,max_new_tokens=self.max_new_tokens,do_sample=False)
            answer=self.processor.decode(generated[0,inputs["input_ids"].shape[-1]:],skip_special_tokens=True)
            try: obj=json.loads(answer)
            except json.JSONDecodeError: continue
            if isinstance(obj,dict):
                out.update({f.name:obj.get(f.name) for f in subset})
        return out
