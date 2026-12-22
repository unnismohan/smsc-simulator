"""
Minimal SMPP v3.4 server implementation.

Supported PDUs:
  bind_transmitter / bind_receiver / bind_transceiver
  enquire_link
  unbind
  submit_sm
  deliver_sm  (outbound, initiated by simulator)

PDU wire format (all big-endian):
  4  bytes  command_length
  4  bytes  command_id
  4  bytes  command_status
  4  bytes  sequence_number
  N  bytes  body
"""

import asyncio
import struct
import logging
from datetime import datetime
from typing import Optional

from config import AppConfig
from models import Message, message_store
from session_manager import session_manager

log = logging.getLogger("smpp_server")

# ── Command IDs ────────────────────────────────────────────────────────────────
CMD_GENERIC_NACK        = 0x80000000
CMD_BIND_RECEIVER       = 0x00000001
CMD_BIND_RECEIVER_RESP  = 0x80000001
CMD_BIND_TRANSMITTER    = 0x00000002
CMD_BIND_TRANSMITTER_RESP = 0x80000002
CMD_SUBMIT_SM           = 0x00000004
CMD_SUBMIT_SM_RESP      = 0x80000004
CMD_DELIVER_SM          = 0x00000005
CMD_DELIVER_SM_RESP     = 0x80000005
CMD_UNBIND              = 0x00000006
CMD_UNBIND_RESP         = 0x80000006
CMD_BIND_TRANSCEIVER    = 0x00000009
CMD_BIND_TRANSCEIVER_RESP = 0x80000009
CMD_ENQUIRE_LINK        = 0x00000015
CMD_ENQUIRE_LINK_RESP   = 0x80000015

# ── Status codes ───────────────────────────────────────────────────────────────
ESME_ROK            = 0x00000000
ESME_RINVPASWD      = 0x0000000E  # invalid password
ESME_RINVSYSID      = 0x0000000F  # invalid system id
ESME_RBINDFAIL      = 0x0000000D  # bind failed

# ── Message ID counter ─────────────────────────────────────────────────────────
_msg_id_counter = 10000


def _next_msg_id() -> str:
    global _msg_id_counter
    _msg_id_counter += 1
    return str(_msg_id_counter)


# ── PDU helpers ────────────────────────────────────────────────────────────────

HEADER_SIZE = 16  # 4 ints × 4 bytes


def encode_header(command_id: int, status: int, sequence: int, body: bytes) -> bytes:
    length = HEADER_SIZE + len(body)
    return struct.pack(">IIII", length, command_id, status, sequence) + body


def decode_header(data: bytes):
    """Return (length, command_id, status, sequence) from first 16 bytes."""
    return struct.unpack(">IIII", data[:HEADER_SIZE])


def read_cstring(data: bytes, offset: int):
    """Read null-terminated string from data starting at offset. Return (str, new_offset)."""
    end = data.index(b"\x00", offset)
    value = data[offset:end].decode("latin-1")
    return value, end + 1


def encode_cstring(s: str) -> bytes:
    return s.encode("latin-1") + b"\x00"


# ── PDU builders ───────────────────────────────────────────────────────────────

def build_bind_resp(resp_cmd_id: int, sequence: int, status: int, system_id: str = "") -> bytes:
    body = encode_cstring(system_id) if status == ESME_ROK else b"\x00"
    return encode_header(resp_cmd_id, status, sequence, body)


def build_enquire_link_resp(sequence: int) -> bytes:
    return encode_header(CMD_ENQUIRE_LINK_RESP, ESME_ROK, sequence, b"")


def build_unbind_resp(sequence: int) -> bytes:
    return encode_header(CMD_UNBIND_RESP, ESME_ROK, sequence, b"")


def build_submit_sm_resp(sequence: int, message_id: str) -> bytes:
    body = encode_cstring(message_id)
    return encode_header(CMD_SUBMIT_SM_RESP, ESME_ROK, sequence, body)


def build_generic_nack(sequence: int, status: int) -> bytes:
    return encode_header(CMD_GENERIC_NACK, status, sequence, b"")


def build_deliver_sm(sequence: int, source: str, destination: str, text: str) -> bytes:
    """Build a deliver_sm PDU."""
    body = b""
    body += encode_cstring("")           # service_type
    body += b"\x00"                      # source_addr_ton (unknown)
    body += b"\x00"                      # source_addr_npi
    body += encode_cstring(source)
    body += b"\x00"                      # dest_addr_ton
    body += b"\x00"                      # dest_addr_npi
    body += encode_cstring(destination)
    body += b"\x00"                      # esm_class
    body += b"\x00"                      # protocol_id
    body += b"\x00"                      # priority_flag
    body += encode_cstring("")           # schedule_delivery_time
    body += encode_cstring("")           # validity_period
    body += b"\x00"                      # registered_delivery
    body += b"\x00"                      # replace_if_present_flag
    body += b"\x00"                      # data_coding (ASCII)
    body += b"\x00"                      # sm_default_msg_id
    encoded_text = text.encode("ascii", errors="replace")
    body += bytes([len(encoded_text)])   # sm_length
    body += encoded_text
    return encode_header(CMD_DELIVER_SM, ESME_ROK, sequence, body)


# ── PDU parsers ────────────────────────────────────────────────────────────────

def parse_bind_body(data: bytes, offset: int):
    """Parse bind PDU body. Returns (system_id, password, system_type)."""
    system_id, offset = read_cstring(data, offset)
    password, offset = read_cstring(data, offset)
    system_type, offset = read_cstring(data, offset)
    # remaining fields (interface_version, addr_ton, addr_npi, address_range) ignored
    return system_id, password


def parse_submit_sm_body(data: bytes, offset: int):
    """Parse submit_sm body. Returns (source, destination, text)."""
    _service_type, offset = read_cstring(data, offset)
    _src_ton = data[offset]; offset += 1
    _src_npi = data[offset]; offset += 1
    source, offset = read_cstring(data, offset)
    _dst_ton = data[offset]; offset += 1
    _dst_npi = data[offset]; offset += 1
    destination, offset = read_cstring(data, offset)
    _esm_class = data[offset]; offset += 1
    _protocol_id = data[offset]; offset += 1
    _priority = data[offset]; offset += 1
    _sched, offset = read_cstring(data, offset)
    _validity, offset = read_cstring(data, offset)
    _reg_del = data[offset]; offset += 1
    _replace = data[offset]; offset += 1
    data_coding = data[offset]; offset += 1
    _default_msg = data[offset]; offset += 1
    sm_length = data[offset]; offset += 1
    raw_text = data[offset: offset + sm_length]

    # data_coding 0 = ASCII/default, 8 = UCS2
    if data_coding == 8:
        text = raw_text.decode("utf-16-be", errors="replace")
    else:
        text = raw_text.decode("latin-1", errors="replace")

    return source, destination, text


# ── Per-connection handler ─────────────────────────────────────────────────────

class SmppClientHandler:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, config: AppConfig):
        self.reader = reader
        self.writer = writer
        self.config = config
        self.session = None
        self._deliver_seq = 1

        peer = writer.get_extra_info("peername")
        self.client_ip = f"{peer[0]}:{peer[1]}" if peer else "unknown"

    async def run(self):
        log.info("Connection from %s", self.client_ip)
        try:
            while True:
                # Read 16-byte header
                header_data = await self._read_exactly(HEADER_SIZE)
                if header_data is None:
                    break

                length, cmd_id, status, sequence = decode_header(header_data)
                body_len = length - HEADER_SIZE
                body = b""
                if body_len > 0:
                    body = await self._read_exactly(body_len)
                    if body is None:
                        break

                await self._dispatch(cmd_id, sequence, body)

        except asyncio.IncompleteReadError:
            pass
        except Exception as e:
            log.exception("Unhandled error on %s: %s", self.client_ip, e)
        finally:
            if self.session:
                log.info("Session %d (%s) disconnected", self.session.session_id, self.session.system_id)
                session_manager.remove_session(self.session.session_id)
            try:
                self.writer.close()
                await self.writer.wait_closed()
            except Exception:
                pass

    async def _read_exactly(self, n: int) -> Optional[bytes]:
        try:
            return await self.reader.readexactly(n)
        except (asyncio.IncompleteReadError, ConnectionResetError):
            return None

    async def _send(self, data: bytes):
        try:
            self.writer.write(data)
            await self.writer.drain()
        except Exception as e:
            log.warning("Send error: %s", e)

    def _auth(self, system_id: str, password: str) -> int:
        # Check runtime-mutable credential store first (managed via web UI)
        try:
            from web_ui import get_credentials
            creds = get_credentials()
            if creds:
                if system_id in creds:
                    if creds[system_id] == password:
                        return ESME_ROK
                    log.warning("Auth failed for %s: wrong password from %s", system_id, self.client_ip)
                    return ESME_RINVPASWD
                log.warning("Auth failed: unknown system_id '%s' from %s", system_id, self.client_ip)
                return ESME_RINVSYSID
        except ImportError:
            pass
        # Fallback to config file users
        for user in self.config.users:
            if user.system_id == system_id:
                if user.password == password:
                    return ESME_ROK
                log.warning("Auth failed for %s: wrong password from %s", system_id, self.client_ip)
                return ESME_RINVPASWD
        log.warning("Auth failed: unknown system_id '%s' from %s", system_id, self.client_ip)
        return ESME_RINVSYSID

    async def _dispatch(self, cmd_id: int, sequence: int, body: bytes):
        if cmd_id in (CMD_BIND_TRANSMITTER, CMD_BIND_RECEIVER, CMD_BIND_TRANSCEIVER):
            await self._handle_bind(cmd_id, sequence, body)

        elif cmd_id == CMD_ENQUIRE_LINK:
            await self._send(build_enquire_link_resp(sequence))

        elif cmd_id == CMD_UNBIND:
            log.info("Unbind from session %s", self.session.session_id if self.session else "?")
            await self._send(build_unbind_resp(sequence))
            self.writer.close()

        elif cmd_id == CMD_SUBMIT_SM:
            await self._handle_submit_sm(sequence, body)

        elif cmd_id == CMD_DELIVER_SM_RESP:
            log.debug("deliver_sm_resp received (seq=%d)", sequence)

        else:
            log.warning("Unknown cmd_id 0x%08X from %s", cmd_id, self.client_ip)
            await self._send(build_generic_nack(sequence, 0x00000003))  # ESME_RINVCMDID

    async def _handle_bind(self, cmd_id: int, sequence: int, body: bytes):
        bind_type_map = {
            CMD_BIND_TRANSMITTER: ("TX", CMD_BIND_TRANSMITTER_RESP),
            CMD_BIND_RECEIVER:    ("RX", CMD_BIND_RECEIVER_RESP),
            CMD_BIND_TRANSCEIVER: ("TRX", CMD_BIND_TRANSCEIVER_RESP),
        }
        bind_type, resp_cmd = bind_type_map[cmd_id]

        try:
            system_id, password = parse_bind_body(body, 0)
        except Exception as e:
            log.error("Failed to parse bind PDU: %s", e)
            await self._send(build_generic_nack(sequence, ESME_RBINDFAIL))
            return

        log.info("Bind %s from %s (system_id=%s)", bind_type, self.client_ip, system_id)
        status = self._auth(system_id, password)

        if status == ESME_ROK:
            self.session = session_manager.add_session(
                client_ip=self.client_ip,
                system_id=system_id,
                bind_type=bind_type,
                writer=self.writer,
                connected_since=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            )
            log.info("Bind success: session_id=%d system_id=%s", self.session.session_id, system_id)
            await self._send(build_bind_resp(resp_cmd, sequence, ESME_ROK, "SMSC_SIM"))
        else:
            await self._send(build_bind_resp(resp_cmd, sequence, status))

    async def _handle_submit_sm(self, sequence: int, body: bytes):
        if not self.session:
            await self._send(build_generic_nack(sequence, 0x00000102))  # ESME_RBINDEX
            return

        try:
            source, destination, text = parse_submit_sm_body(body, 0)
        except Exception as e:
            log.error("Failed to parse submit_sm: %s", e)
            await self._send(build_generic_nack(sequence, 0x00000008))  # ESME_RSYSERR
            return

        msg_id = _next_msg_id()
        ts = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

        log.info(
            "submit_sm [session=%d] src=%s dst=%s msg_id=%s text=%r",
            self.session.session_id, source, destination, msg_id, text,
        )

        msg = Message(
            timestamp=ts,
            source=source,
            destination=destination,
            text=text,
            message_id=msg_id,
            sequence=sequence,
            direction="MO",
            system_id=self.session.system_id,
        )
        message_store.add(msg)

        await self._send(build_submit_sm_resp(sequence, msg_id))

    async def send_deliver_sm(self, source: str, destination: str, text: str) -> bool:
        """Send deliver_sm to this ESME. Returns True on success."""
        if not self.session:
            return False
        seq = self._deliver_seq
        self._deliver_seq += 1
        pdu = build_deliver_sm(seq, source, destination, text)
        log.info(
            "deliver_sm [session=%d] src=%s dst=%s text=%r",
            self.session.session_id, source, destination, text,
        )
        await self._send(pdu)

        ts = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        msg = Message(
            timestamp=ts,
            source=source,
            destination=destination,
            text=text,
            message_id=_next_msg_id(),
            sequence=seq,
            direction="MT",
            system_id=self.session.system_id,
        )
        message_store.add(msg)
        return True


# ── Server ─────────────────────────────────────────────────────────────────────

# Registry: session_id -> SmppClientHandler (so web_ui can call send_deliver_sm)
_handlers: dict = {}
_handlers_lock = asyncio.Lock()


async def _client_connected(reader, writer, config):
    handler = SmppClientHandler(reader, writer, config)
    await handler.run()
    # cleanup from registry after disconnect
    if handler.session:
        async with _handlers_lock:
            _handlers.pop(handler.session.session_id, None)


async def get_handler(session_id: int) -> Optional[SmppClientHandler]:
    async with _handlers_lock:
        return _handlers.get(session_id)


# Monkey-patch: register handler after successful bind
_original_add_session = session_manager.add_session


def _patched_add_session(client_ip, system_id, bind_type, writer, connected_since):
    session = _original_add_session(client_ip, system_id, bind_type, writer, connected_since)
    return session


session_manager.add_session = _patched_add_session


async def start_smpp_server(config: AppConfig):
    async def handler(reader, writer):
        h = SmppClientHandler(reader, writer, config)
        # We need to store handler so deliver_sm can be dispatched.
        # We won't know session_id until after bind, so we patch add_session.
        original = session_manager.add_session

        def capturing_add(client_ip, system_id, bind_type, writer, connected_since):
            session = original(client_ip, system_id, bind_type, writer, connected_since)
            _handlers[session.session_id] = h
            return session

        session_manager.add_session = capturing_add
        try:
            await h.run()
        finally:
            session_manager.add_session = original
            if h.session:
                _handlers.pop(h.session.session_id, None)

    server = await asyncio.start_server(
        handler, config.smpp.host, config.smpp.port
    )
    addrs = ", ".join(str(s.getsockname()) for s in server.sockets)
    log.info("SMPP server listening on %s", addrs)
    return server
