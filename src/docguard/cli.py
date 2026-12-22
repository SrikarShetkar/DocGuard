import argparse,json,sys
from pathlib import Path
from .extractor import DocGuardExtractor
from .dataset import generate_dataset
from .evaluate import evaluate

def emit(obj,output=None):
    text=json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+"\n"
    if output: Path(output).write_text(text,encoding="utf-8")
    else: print(text,end="")

def make_engine(args):
    model=None
    if args.model:
        from .model import QwenProposalModel
        model=QwenProposalModel(args.model,adapter=args.adapter,four_bit=args.four_bit)
    return DocGuardExtractor(model,ocr=args.ocr)

def engine_options(p):
    p.add_argument("--ocr",action="store_true"); p.add_argument("--model",help="Optional Hugging Face Qwen2.5-VL model ID")
    p.add_argument("--adapter"); p.add_argument("--four-bit",action="store_true")

def main():
    parser=argparse.ArgumentParser(prog="docguard")
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("extract"); p.add_argument("--document",required=True); p.add_argument("--schema",required=True); p.add_argument("--output"); engine_options(p)
    p=sub.add_parser("batch"); p.add_argument("--input-dir",required=True); p.add_argument("--schema",required=True); p.add_argument("--output-dir",required=True); engine_options(p)
    p=sub.add_parser("generate"); p.add_argument("--output-dir",required=True); p.add_argument("--count",type=int,default=100); p.add_argument("--seed",type=int,default=42)
    p=sub.add_parser("evaluate"); p.add_argument("--manifest",required=True); p.add_argument("--split",choices=["train","validation","test","all"],default="test"); p.add_argument("--output"); engine_options(p)
    p=sub.add_parser("serve"); p.add_argument("--host",default="127.0.0.1"); p.add_argument("--port",type=int,default=8000)
    args=parser.parse_args()
    try:
        if args.command=="extract": emit(make_engine(args).analyze(args.document,json.loads(Path(args.schema).read_text(encoding="utf-8"))),args.output)
        elif args.command=="batch":
            engine=make_engine(args); schema=json.loads(Path(args.schema).read_text(encoding="utf-8")); dest=Path(args.output_dir); dest.mkdir(parents=True,exist_ok=True)
            errors={}; processed=0
            for file in sorted(Path(args.input_dir).iterdir()):
                if file.is_file() and file.suffix.lower() in {".pdf",".txt"}:
                    try: emit(engine.analyze(file,schema),dest/(file.name+".json")); processed+=1
                    except Exception as exc: errors[file.name]=str(exc)
            emit({"processed":processed,"errors":errors})
            if errors: return 1
        elif args.command=="generate": emit(generate_dataset(args.output_dir,args.count,args.seed))
        elif args.command=="evaluate": emit(evaluate(args.manifest,args.split,make_engine(args)),args.output)
        elif args.command=="serve":
            import uvicorn
            uvicorn.run("docguard.api:app",host=args.host,port=args.port)
    except (ValueError,OSError,RuntimeError) as e:
        print(f"docguard: {e}",file=sys.stderr); return 1
    return 0

if __name__=="__main__": raise SystemExit(main())
