from fastapi import FastAPI, File, UploadFile
from fastapi.responses import HTMLResponse
import uvicorn
import dashscope
from dashscope import Generation
from PyPDF2 import PdfReader
from docx import Document
from pptx import Presentation
import io
import os

# 从环境变量读取 API Key，安全不泄露
dashscope.api_key = os.getenv("DASHSCOPE_API_KEY")

app = FastAPI()
chat_history = []

html = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>千问AI在线</title>
<style>
*{margin:0;padding:0;box-sizing:border-box;font-family:微软雅黑}
body{background:#f0f2f5;display:flex;justify-content:center;align-items:center;height:100vh}
.chat{width:900px;height:85vh;background:white;border-radius:12px;display:flex;flex-direction:column}
.head{background:#1677ff;color:white;padding:14px 20px;font-weight:bold}
.msg-box{flex:1;padding:20px;overflow-y:auto;background:#fafafa}
.msg{display:flex;margin-bottom:15px;max-width:80%}
.msg.user{margin-left:auto;flex-direction:row-reverse}
.avatar{width:38px;height:38px;border-radius:50%;margin:0 10px;display:flex;align-items:center;justify-content:center;color:white}
.msg.user .avatar{background:#1677ff}
.msg.ai .avatar{background:#52c41a}
.text{padding:10px 14px;border-radius:10px;background:white;box-shadow:0 1px 3px #0000001a;white-space:pre-wrap;user-select:text}
.msg.user .text{background:#1677ff;color:white}
.input-area{padding:15px 20px;border-top:1px solid #eee}
#input{width:100%;height:50px;padding:12px 14px;border:1px solid #ddd;border-radius:8px;font-size:14px;resize:none;outline:none}
.btn-row{display:flex;gap:10px;margin-top:8px}
button{padding:8px 16px;background:#1677ff;color:white;border:none;border-radius:8px;cursor:pointer}
#file{display:none}
label{padding:8px 12px;background:#f5f5f5;border-radius:8px;cursor:pointer}
</style>
</head>
<body>
<div class="chat">
  <div class="head">千问AI永久在线版</div>
  <div class="msg-box" id="msg-box"></div>
  <div class="input-area">
    <textarea id="input" placeholder="输入消息..."></textarea>
    <div class="btn-row">
      <button id="send">发送</button>
      <label for="file">📎上传文件</label>
      <input type="file" id="file" accept=".txt,.pdf,.docx,.pptx,.jpg,.png">
    </div>
  </div>
</div>

<script>
const box = document.getElementById('msg-box');
const input = document.getElementById('input');
const send = document.getElementById('send');
const file = document.getElementById('file');

function addMsg(role,content){
  const div = document.createElement('div');
  div.className='msg '+role;
  div.innerHTML=`<div class="avatar">${role=='user'?'我':'AI'}</div><div class="text">${content}</div>`;
  box.appendChild(div);
  box.scrollTop=box.scrollHeight;
}

async function sendText(){
  const t = input.value.trim();
  if(!t)return;
  const text = t;
  input.value='';
  addMsg('user',text);
  const r=await fetch('/chat?q='+encodeURIComponent(text));
  const d=await r.json();
  addMsg('ai',d.answer);
}

send.onclick=sendText;
input.onkeydown=e=>{
  if(e.key=='Enter'&&!e.shiftKey){
    e.preventDefault();
    sendText();
  }
};

file.onchange=async()=>{
  const f=file.files[0];
  if(!f)return;
  const fd=new FormData();
  fd.append('file',f);
  addMsg('user',`📎上传：${f.name}`);
  const r=await fetch('/upload',{method:'POST',body:fd});
  const d=await r.json();
  addMsg('ai',d.answer||d.error);
};
</script>
</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
def home():
    return HTMLResponse(html)

@app.get("/chat")
def chat(q:str):
    global chat_history
    chat_history.append({"role":"user","content":q})
    res=Generation.call(model="qwen-turbo",messages=chat_history,result_format="message")
    ans=res.output.choices[0].message.content
    chat_history.append({"role":"assistant","content":ans})
    return {"answer":ans}

@app.post("/upload")
async def upload(file:UploadFile=File(...)):
    global chat_history
    name=file.filename
    ext=name.split(".")[-1].lower()
    content=""
    try:
        data=await file.read()
        if ext=="txt":
            content=data.decode("utf-8",errors="replace")
        elif ext=="pdf":
            pdf=PdfReader(io.BytesIO(data))
            for p in pdf.pages:
                t=p.extract_text()
                if t:content+=t+"\n"
        elif ext=="docx":
            doc=Document(io.BytesIO(data))
            for p in doc.paragraphs:
                content+=p.text+"\n"
        elif ext=="pptx":
            prs=Presentation(io.BytesIO(data))
            for s in prs.slides:
                for sh in s.shapes:
                    if hasattr(sh,"text"):
                        content+=sh.text+"\n"
        elif ext in ["jpg","jpeg","png"]:
            prompt=f"📷图片：{name}（文本模型无法解析）"
            chat_history.append({"role":"user","content":prompt})
            return {"answer":prompt}
        else:
            return {"answer":"不支持此格式"}
        
        prompt=f"文件：{name}\n内容：{content[:6000]}"
        chat_history.append({"role":"user","content":prompt})
        res=Generation.call(model="qwen-turbo",messages=chat_history,result_format="message")
        ans=res.output.choices[0].message.content
        chat_history.append({"role":"assistant","content":ans})
        return {"answer":f"✅解析成功！\n{ans}"}
    except Exception as e:
        return {"error":"失败："+str(e)}
