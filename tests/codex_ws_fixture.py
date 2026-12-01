"""Minimal uncompressed WebSocket framing for offline real-binary tests only."""
import base64
import hashlib
import json
import os
import socket
import struct


def read_exact(stream, size):
    data = b''
    while len(data) < size:
        part = stream.read(size-len(data))
        if not part:
            raise EOFError()
        data += part
    return data


def send_frame(sock, value, masked=False, opcode=1):
    payload = json.dumps(value).encode() if not isinstance(value, bytes) else value
    size = len(payload); flag = 128 if masked else 0
    prefix = bytes([128|opcode, flag|size]) if size < 126 else bytes([128|opcode, flag|126])+struct.pack('!H', size) if size < 65536 else bytes([128|opcode, flag|127])+struct.pack('!Q', size)
    if masked:
        mask = os.urandom(4)
        payload = mask+bytes(v^mask[i%4] for i,v in enumerate(payload))
    sock.sendall(prefix+payload)


def receive(stream):
    first, second = read_exact(stream, 2)
    if first & 112:
        raise AssertionError('fixture expects uncompressed unfragmented frames')
    size = second & 127
    if size == 126: size = struct.unpack('!H', read_exact(stream,2))[0]
    if size == 127: size = struct.unpack('!Q', read_exact(stream,8))[0]
    if size > 16 << 20: raise AssertionError('fixture frame too large')
    mask = read_exact(stream,4) if second & 128 else None
    data = read_exact(stream,size)
    if mask: data = bytes(v^mask[i%4] for i,v in enumerate(data))
    return first & 15, data


def accept(handler):
    nonce = handler.headers['Sec-WebSocket-Key']
    digest = base64.b64encode(hashlib.sha1((nonce+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
    handler.send_response(101);handler.send_header('Upgrade','websocket');handler.send_header('Connection','Upgrade');handler.send_header('Sec-WebSocket-Accept',digest);handler.end_headers()


def connect(port, path, key):
    sock = socket.create_connection(('127.0.0.1',port),timeout=15)
    nonce = base64.b64encode(os.urandom(16)).decode()
    sock.sendall(('GET '+path+' HTTP/1.1\r\nHost: 127.0.0.1\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: '+nonce+'\r\nAuthorization: Bearer '+key+'\r\n\r\n').encode())
    stream = sock.makefile('rb');status = stream.readline()
    assert b'101' in status,status
    while stream.readline() != b'\r\n': pass
    return sock,stream


def complete(sock, stream, text, model):
    send_frame(sock,{'type':'response.create','model':model,'input':[{'role':'user','content':text}],'stream':True},True)
    events=[]
    for _ in range(30):
        op,data=receive(stream)
        if op==9:send_frame(sock,data,True,10);continue
        assert op==1,(op,data)
        event=json.loads(data);events.append(event)
        assert event.get('type')!='error',event
        if event.get('type') in ('response.completed','response.done'):return events
    raise AssertionError('no terminal response')
