"""
Quick ESME test client for the SMSC Simulator.

Usage:
    python test_esme.py                        # bind + send 1 test SMS
    python test_esme.py --count 5              # send 5 SMS
    python test_esme.py --host 127.0.0.1       # custom host
    python test_esme.py --listen               # bind_transceiver, keep open to receive deliver_sm
"""

import asyncio
import argparse
import struct
import logging
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("test_esme")

# ── PDU constants ─────────────────────────────────────────────────────────────
CMD_BIND_TRANSCEIVER      = 0x00000009
CMD_BIND_TRANSCEIVER_RESP = 0x80000009
CMD_SUBMIT_SM             = 0x00000004
CMD_SUBMIT_SM_RESP        = 0x80000004
CMD_DELIVER_SM            = 0x00000005
CMD_DELIVER_SM_RESP       = 0x80000005
CMD_ENQUIRE_LINK          = 0x00000015
CMD_ENQUIRE_LINK_RESP     = 0x80000015
CMD_UNBIND                = 0x00000006
CMD_UNBIND_RESP           = 0x80000006
CMD_GENERIC_NACK          = 0x80000000

ESME_ROK = 0x00000000
HEADER   = 16


# ── PDU helpers ───────────────────────────────────────────────────────────────

def pack_header(cmd_id, status, seq, body=b""):
    length = HEADER + len(body)
    return struct.pack(">IIII", length, cmd_id, status, seq) + body

def unpack_header(data):
    return struct.unpack(">IIII", data[:HEADER])

def cstr(s):
    return s.encode("latin-1") + b"\x00"

def read_cstr(data, offset):
    end = data.index(b"\x00", offset)
    return data[offset:end].decode("latin-1"), end + 1


# ── PDU builders ──────────────────────────────────────────────────────────────

def build_bind_transceiver(seq, system_id, password, system_type=""):
    body  = cstr(system_id)
    body += cstr(password)
    body += cstr(system_type)
    body += b"\x34"          # interface_version = 3.4
    body += b"\x00\x00"      # addr_ton, addr_npi
    body += cstr("")         # address_range
    return pack_header(CMD_BIND_TRANSCEIVER, 0, seq, body)


def build_submit_sm(seq, src, dst, text):
    encoded = text.encode("ascii", errors="replace")
    body  = cstr("")         # service_type
    body += b"\x00\x00"     # src_ton, src_npi
    body += cstr(src)
    body += b"\x00\x00"     # dst_ton, dst_npi
    body += cstr(dst)
    body += b"\x00"         # esm_class
    body += b"\x00"         # protocol_id
    body += b"\x00"         # priority_flag
    body += cstr("")        # schedule_delivery_time
    body += cstr("")        # validity_period
    body += b"\x00"         # registered_delivery
    body += b"\x00"         # replace_if_present_flag
    body += b"\x00"         # data_coding (ASCII)
    body += b"\x00"         # sm_default_msg_id
    body += bytes([len(encoded)])
    body += encoded
    return pack_header(CMD_SUBMIT_SM, 0, seq, body)


def build_deliver_sm_resp(seq):
    return pack_header(CMD_DELIVER_SM_RESP, ESME_ROK, seq, cstr(""))


def build_enquire_link_resp(seq):
    return pack_header(CMD_ENQUIRE_LINK_RESP, ESME_ROK, seq)


def build_unbind(seq):
    return pack_header(CMD_UNBIND, 0, seq)


# ── Deliver_sm parser ─────────────────────────────────────────────────────────

def parse_deliver_sm(body):
    try:
        off = 0
        _, off = read_cstr(body, off)          # service_type
        off += 2                                # ton, npi
        src, off = read_cstr(body, off)
        off += 2
        dst, off = read_cstr(body, off)
        off += 3                                # esm_class, protocol_id, priority
        _, off = read_cstr(body, off)           # schedule
        _, off = read_cstr(body, off)           # validity
        off += 2                                # reg_del, replace
        data_coding = body[off]; off += 1
        off += 1                                # default_msg_id
        sm_len = body[off]; off += 1
        raw = body[off:off + sm_len]
        text = raw.decode("utf-16-be" if data_coding == 8 else "latin-1", errors="replace")
        return src, dst, text
    except Exception as e:
        return "?", "?", f"<parse error: {e}>"


# ── ESME client ───────────────────────────────────────────────────────────────

class EsmeClient:
    def __init__(self, host, port, system_id, password):
        self.host = host
        self.port = port
        self.system_id = system_id
        self.password = password
        self.seq = 0
        self.reader = None
        self.writer = None

    def _next_seq(self):
        self.seq += 1
        return self.seq

    async def connect(self):
        self.reader, self.writer = await asyncio.open_connection(self.host, self.port)
        log.info("Connected to %s:%d", self.host, self.port)

    async def _send(self, data):
        self.writer.write(data)
        await self.writer.drain()

    async def _recv_pdu(self):
        header = await self.reader.readexactly(HEADER)
        length, cmd_id, status, seq = unpack_header(header)
        body = b""
        if length > HEADER:
            body = await self.reader.readexactly(length - HEADER)
        return cmd_id, status, seq, body

    async def bind(self):
        seq = self._next_seq()
        await self._send(build_bind_transceiver(seq, self.system_id, self.password))
        cmd_id, status, _, body = await self._recv_pdu()
        if cmd_id == CMD_BIND_TRANSCEIVER_RESP and status == ESME_ROK:
            log.info("Bind successful (TRX)")
            return True
        log.error("Bind failed: cmd=0x%08X status=0x%08X", cmd_id, status)
        return False

    async def submit_sm(self, src, dst, text):
        seq = self._next_seq()
        await self._send(build_submit_sm(seq, src, dst, text))
        cmd_id, status, _, body = await self._recv_pdu()
        if cmd_id == CMD_SUBMIT_SM_RESP and status == ESME_ROK:
            msg_id, _ = read_cstr(body, 0)
            log.info("submit_sm OK  msg_id=%s  src=%s dst=%s text=%r", msg_id, src, dst, text)
            return msg_id
        log.error("submit_sm failed: status=0x%08X", status)
        return None

    async def unbind(self):
        await self._send(build_unbind(self._next_seq()))
        try:
            await asyncio.wait_for(self._recv_pdu(), timeout=3)
        except asyncio.TimeoutError:
            pass
        log.info("Unbound")

    async def listen(self):
        """Keep connection open, handle incoming deliver_sm and enquire_link."""
        log.info("Listening for deliver_sm ... (Ctrl+C to stop)")
        while True:
            cmd_id, status, seq, body = await self._recv_pdu()

            if cmd_id == CMD_DELIVER_SM:
                src, dst, text = parse_deliver_sm(body)
                log.info(">>> deliver_sm  src=%s dst=%s text=%r", src, dst, text)
                await self._send(build_deliver_sm_resp(seq))

            elif cmd_id == CMD_ENQUIRE_LINK:
                await self._send(build_enquire_link_resp(seq))
                log.debug("enquire_link_resp sent")

            elif cmd_id == CMD_UNBIND:
                log.info("Received unbind from SMSC")
                await self._send(pack_header(CMD_UNBIND_RESP, ESME_ROK, seq))
                break

            else:
                log.warning("Unhandled PDU cmd=0x%08X", cmd_id)

    async def close(self):
        try:
            self.writer.close()
            await self.writer.wait_closed()
        except Exception:
            pass


# ── Main ──────────────────────────────────────────────────────────────────────

async def run(args):
    client = EsmeClient(args.host, args.port, args.system_id, args.password)
    await client.connect()

    if not await client.bind():
        await client.close()
        return

    for i in range(args.count):
        ts = datetime.now().strftime("%H:%M:%S")
        text = args.message or f"Test SMS #{i+1} at {ts}"
        await client.submit_sm(args.src, args.dst, text)
        if args.count > 1 and i < args.count - 1:
            await asyncio.sleep(0.5)

    if args.listen:
        try:
            await client.listen()
        except (KeyboardInterrupt, asyncio.CancelledError):
            pass
    else:
        await client.unbind()

    await client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SMPP ESME test client")
    parser.add_argument("--host",      default="127.0.0.1",    help="SMSC host")
    parser.add_argument("--port",      default=2775, type=int, help="SMSC port")
    parser.add_argument("--system-id", default="testclient",   dest="system_id")
    parser.add_argument("--password",  default="password123")
    parser.add_argument("--src",       default="94770000000",  help="Source address")
    parser.add_argument("--dst",       default="94771111111",  help="Destination address")
    parser.add_argument("--message",   default=None,           help="Custom message text")
    parser.add_argument("--count",     default=1,  type=int,   help="Number of SMS to send")
    parser.add_argument("--listen",    action="store_true",    help="Stay open and receive deliver_sm")
    args = parser.parse_args()

    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        pass
