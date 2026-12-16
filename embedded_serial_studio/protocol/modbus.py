"""Register-oriented Modbus RTU operations and incremental response matching."""
import struct
from .checksums import crc16_modbus


def seal(body):
    return body+crc16_modbus(body).to_bytes(2,'little')


def request(unit,fn,start,count,words=()):
    if not 1<=unit<=247 or fn not in (3,4,6,16):
        raise ValueError('Invalid unit or function')
    if fn in (6,16):
        count=len(words)
        if not 1<=count<=(1 if fn==6 else 123) or any(not 0<=v<=65535 for v in words):
            raise ValueError('Expected 1 / 1–123 registers, each 0–65535')
    elif not 1<=count<=125:
        raise ValueError('Expected 1–125 registers')
    if not 0<=start<=65536-count:
        raise ValueError('Address range exceeds 65535')
    body=struct.pack('>BBHH',unit,fn,start,words[0] if fn==6 else count)
    if fn==16:
        body+=bytes([count*2])+struct.pack(f'>{count}H',*words)
    return seal(body)


def decode(frame):
    if len(frame)<5 or len(frame)>256 or seal(frame[:-2])!=frame:
        raise ValueError('CRC / length error')
    unit,fn=frame[:2]
    if not 1<=unit<=247:
        raise ValueError('Invalid unit')
    if fn in (131,132,134,144) and len(frame)==5:
        return 'Exception',[(None,frame[2])]
    if fn in (3,4) and len(frame)==frame[2]+5 and 2<=frame[2]<=250 and not frame[2]%2:
        return 'Response',list(enumerate(struct.unpack(f'>{frame[2]//2}H',frame[3:-2])))
    if len(frame)>=8 and fn in (3,4,6,16):
        start,n=struct.unpack('>HH',frame[2:6])
        if fn==6 and len(frame)==8:
            return 'Write / echo',[(start,n)]
        if 1<=n<=(123 if fn==16 else 125) and start+n<=65536:
            if len(frame)==8:
                return ('Confirmation' if fn==16 else 'Request'),[(start,n)]
            if fn==16 and len(frame)==9+n*2 and frame[6]==2*n:
                return 'Write',list(enumerate(struct.unpack(f'>{n}H',frame[7:-2]),start))
    raise ValueError('Unsupported function or length')


class Matcher:
    def __init__(self,query):
        self.query=query
        self.buf=bytearray()
        self.errors=0

    def feed(self,data):
        self.buf.extend(data)
        q=self.query
        size=5+2*int.from_bytes(q[4:6],'big') if q[1] in (3,4) else 8
        cursor=0
        while True:
            pos=self.buf.find(q[:1],cursor)
            if pos<0:
                self.buf.clear()
                return
            cursor=pos+1
            if len(self.buf)-pos<3:
                break
            fn=self.buf[pos+1]
            if fn==q[1] | 128:
                need=5
            elif fn==q[1] and (fn not in (3,4) or self.buf[pos+2]==size-5):
                need=size
            else:
                continue
            if len(self.buf)-pos<need:
                break
            frame=bytes(self.buf[pos:pos+need])
            if seal(frame[:-2])!=frame:
                self.errors+=1
                continue
            if fn in (6,16) and frame[:6]!=q[:6]:
                continue
            self.buf.clear()
            return frame
        del self.buf[:pos]
