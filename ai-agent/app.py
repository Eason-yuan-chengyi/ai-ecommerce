from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel
from typing import Optional

from memory import init_db, get_user_profile_record, refresh_user_profile, get_display_history
from react_engine import run_react_agent, run_react_agent_stream
from deepseek_tools import deepseek_ocr, deepseek_asr, deepseek_tts

init_db()

app = FastAPI(title="StarMall ReAct AI Agent", version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str
    user_key: str = "guest_default"
    user_id: Optional[int] = None
    nick_name: Optional[str] = "游客"


class TTSRequest(BaseModel):
    text: str
    voice_id: Optional[str] = "stella"


@app.get("/health")
def health():
    return {"status": "ok", "service": "starmall-react-agent"}


@app.post("/agent/chat")
def agent_chat(req: ChatRequest):
    if not req.message or not req.message.strip():
        raise HTTPException(status_code=400, detail="消息不能为空")
    return run_react_agent(
        user_key=req.user_key,
        user_message=req.message.strip(),
        user_id=req.user_id,
        nick_name=req.nick_name or "游客",
    )


@app.post("/agent/chat/stream")
def agent_chat_stream(req: ChatRequest):
    if not req.message or not req.message.strip():
        raise HTTPException(status_code=400, detail="消息不能为空")
    return StreamingResponse(
        run_react_agent_stream(
            user_key=req.user_key,
            user_message=req.message.strip(),
            user_id=req.user_id,
            nick_name=req.nick_name or "游客",
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/agent/history/{user_key}")
def agent_history(user_key: str):
    return {"history": get_display_history(user_key, limit=20)}


@app.get("/agent/profile/{user_key}")
def get_profile(user_key: str):
    return get_user_profile_record(user_key)


@app.post("/agent/profile/{user_key}/refresh")
def manual_refresh_profile(user_key: str, user_id: Optional[int] = None):
    return refresh_user_profile(user_key, user_id=user_id)


@app.post("/agent/ocr")
async def agent_ocr(file: UploadFile = File(...)):
    data = await file.read()
    try:
        return deepseek_ocr(data, file.filename or "image.png", file.content_type or "image/png")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OCR识别失败: {str(e)}")


@app.post("/agent/asr")
async def agent_asr(file: UploadFile = File(...)):
    data = await file.read()
    try:
        return deepseek_asr(data, file.filename or "voice.wav", file.content_type or "audio/wav")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"语音识别失败: {str(e)}")


@app.post("/agent/tts")
def agent_tts(req: TTSRequest):
    try:
        wav_bytes = deepseek_tts(req.text, voice_id=req.voice_id or "stella")
        return Response(content=wav_bytes, media_type="audio/wav")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"语音合成失败: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8001)
