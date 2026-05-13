import socketio

sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins="*",
    logger=False,
    engineio_logger=False,
)


@sio.event
async def connect(sid, environ, auth):
    pass


@sio.event
async def disconnect(sid):
    pass


@sio.event
async def join_room(sid, data):
    room = data.get("room") if isinstance(data, dict) else data
    if room:
        await sio.enter_room(sid, room)


@sio.event
async def leave_room(sid, data):
    room = data.get("room") if isinstance(data, dict) else data
    if room:
        await sio.leave_room(sid, room)
