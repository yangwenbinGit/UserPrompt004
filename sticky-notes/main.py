import asyncio
import os
import sqlite3
import threading
import uuid
from datetime import datetime
from typing import Dict, List, Set

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Request, Depends
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
if not os.path.exists(STATIC_DIR):
    os.makedirs(STATIC_DIR)

app = FastAPI(title="实时便签板系统")

db_connection = None
db_lock = threading.Lock()

active_connections: Dict[str, WebSocket] = {}
connections_lock = asyncio.Lock()

sessions: Dict[str, str] = {}

USERS = {
    "admin001": "admin001",
    "admin002": "admin002",
    "admin003": "admin003"
}


def init_db():
    global db_connection
    with db_lock:
        db_connection = sqlite3.connect(":memory:", check_same_thread=False)
        cursor = db_connection.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                author TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        db_connection.commit()
        print("[DB] 数据库初始化完成")


init_db()


class NoteCreate(BaseModel):
    content: str


class NoteResponse(BaseModel):
    id: int
    content: str
    author: str
    created_at: str


class LoginRequest(BaseModel):
    username: str
    password: str


def get_current_user(request: Request) -> str:
    session_id = request.cookies.get("session_id")
    if not session_id or session_id not in sessions:
        raise HTTPException(status_code=401, detail="未登录")
    return sessions[session_id]


@app.get("/", response_class=HTMLResponse)
async def get_index():
    index_path = os.path.join(STATIC_DIR, "index.html")
    return FileResponse(index_path)


@app.post("/api/login")
async def login(login_req: LoginRequest):
    username = login_req.username
    password = login_req.password
    
    if username not in USERS:
        raise HTTPException(status_code=401, detail="用户名不存在")
    
    if USERS[username] != password:
        raise HTTPException(status_code=401, detail="密码错误")
    
    session_id = str(uuid.uuid4())
    sessions[session_id] = username
    
    response = JSONResponse(content={
        "success": True,
        "username": username,
        "session_id": session_id,
        "message": "登录成功"
    })
    response.set_cookie(key="session_id", value=session_id, httponly=True)
    
    print(f"[API] 用户登录: {username}, session_id: {session_id}")
    return response


@app.post("/api/logout")
async def logout(username: str = Depends(get_current_user)):
    print(f"[API] 用户登出: {username}")
    response = JSONResponse(content={"success": True, "message": "登出成功"})
    response.delete_cookie("session_id")
    return response


@app.get("/api/me")
async def get_me(username: str = Depends(get_current_user)):
    return {"username": username, "logged_in": True}


@app.get("/api/notes", response_model=List[NoteResponse])
async def get_notes(username: str = Depends(get_current_user)):
    with db_lock:
        cursor = db_connection.cursor()
        cursor.execute("SELECT id, content, author, created_at FROM notes ORDER BY created_at DESC")
        rows = cursor.fetchall()
        return [
            {"id": row[0], "content": row[1], "author": row[2], "created_at": row[3]}
            for row in rows
        ]


@app.post("/api/notes", response_model=NoteResponse)
async def create_note(note: NoteCreate, username: str = Depends(get_current_user)):
    if not note.content.strip():
        raise HTTPException(status_code=400, detail="内容不能为空")
    
    now = datetime.now().isoformat()
    with db_lock:
        cursor = db_connection.cursor()
        cursor.execute(
            "INSERT INTO notes (content, author, created_at) VALUES (?, ?, ?)",
            (note.content, username, now)
        )
        note_id = cursor.lastrowid
        db_connection.commit()
    
    created_note = {
        "id": note_id,
        "content": note.content,
        "author": username,
        "created_at": now
    }
    
    print(f"[API] 添加便签: ID={note_id}, Author={username}")
    await broadcast_message({"type": "add", "data": created_note})
    return created_note


@app.delete("/api/notes/{note_id}")
async def delete_note(note_id: int, username: str = Depends(get_current_user)):
    with db_lock:
        cursor = db_connection.cursor()
        cursor.execute("SELECT id, author FROM notes WHERE id = ?", (note_id,))
        result = cursor.fetchone()
        
        if not result:
            raise HTTPException(status_code=404, detail="便签不存在")
        
        note_author = result[1]
        
        if note_author != username:
            raise HTTPException(status_code=403, detail="您只能删除自己创建的便签")
        
        cursor.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        db_connection.commit()
    
    print(f"[API] 删除便签: ID={note_id}, Author={username}")
    await broadcast_message({"type": "delete", "id": note_id})
    return {"message": "便签删除成功", "success": True}


async def broadcast_message(message: Dict):
    async with connections_lock:
        print(f"[WebSocket] 准备广播消息: {message}, 当前连接数: {len(active_connections)}")
        disconnected = set()
        for user, connection in active_connections.items():
            try:
                await connection.send_json(message)
                print(f"[WebSocket] 消息发送给用户: {user}")
            except Exception as e:
                print(f"[WebSocket] 发送消息给 {user} 失败: {e}")
                disconnected.add(user)
        
        for user in disconnected:
            del active_connections[user]
            print(f"[WebSocket] 移除断开的连接: {user}, 剩余连接数: {len(active_connections)}")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, session_id: str = None):
    await websocket.accept()
    
    if session_id and session_id in sessions:
        username = sessions[session_id]
        print(f"[WebSocket] 通过URL参数认证成功: {username}")
    else:
        cookies = websocket.cookies
        session_id_from_cookie = cookies.get("session_id")
        
        if not session_id_from_cookie or session_id_from_cookie not in sessions:
            print(f"[WebSocket] 未授权的连接尝试, URL session_id: {session_id}, Cookie session_id: {session_id_from_cookie}")
            print(f"[WebSocket] 当前有效 sessions: {list(sessions.keys())}")
            await websocket.send_json({"type": "error", "message": "未授权"})
            await websocket.close(code=1008, reason="未授权")
            return
        
        username = sessions[session_id_from_cookie]
        print(f"[WebSocket] 通过Cookie认证成功: {username}")
    
    async with connections_lock:
        active_connections[username] = websocket
        print(f"[WebSocket] 用户 {username} 已连接，当前连接数: {len(active_connections)}")
    
    try:
        while True:
            data = await websocket.receive_text()
            try:
                message = __import__('json').loads(data)
                if message.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
            except Exception:
                pass
    except WebSocketDisconnect:
        print(f"[WebSocket] 用户 {username} 断开连接")
    finally:
        async with connections_lock:
            if username in active_connections:
                del active_connections[username]
                print(f"[WebSocket] 用户 {username} 已移除，剩余连接数: {len(active_connections)}")


@app.on_event("startup")
async def startup_event():
    print("========================================")
    print("  实时便签板系统启动成功！")
    print("========================================")
    print("  访问地址: http://localhost:8001")
    print("  WebSocket: ws://localhost:8001/ws")
    print("========================================")
    print("  用户列表:")
    for user in USERS:
        print(f"    - 用户名: {user}, 密码: {USERS[user]}")
    print("========================================")
    print("  功能说明:")
    print("  - 登录后可添加、删除自己的便签")
    print("  - 实时同步所有用户的操作")
    print("  - 只能删除自己创建的便签")
    print("========================================")


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8001, reload=False)
