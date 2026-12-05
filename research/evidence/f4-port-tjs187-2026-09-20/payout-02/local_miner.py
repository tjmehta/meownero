"""Two independent stratum sessions sharing one read-only RandomX dataset.

Uses the pinned library's real rx/0 implementation. No hash or difficulty stub.
Only public work blobs, nonces and results are recorded by the caller.
"""
import ctypes as C
import json
import socket
import threading
import time

MAX_HASH = (1 << 256) - 1

class RandomX:
    def __init__(self, library, seed):
        self.lib = C.CDLL(library)
        signatures = {
            'randomx_get_flags': ([], C.c_int),
            'randomx_alloc_cache': ([C.c_int], C.c_void_p),
            'randomx_init_cache': ([C.c_void_p, C.c_void_p, C.c_size_t], None),
            'randomx_release_cache': ([C.c_void_p], None),
            'randomx_alloc_dataset': ([C.c_int], C.c_void_p),
            'randomx_dataset_item_count': ([], C.c_ulong),
            'randomx_init_dataset': ([C.c_void_p, C.c_void_p, C.c_ulong, C.c_ulong], None),
            'randomx_release_dataset': ([C.c_void_p], None),
            'randomx_create_vm': ([C.c_int, C.c_void_p, C.c_void_p], C.c_void_p),
            'randomx_destroy_vm': ([C.c_void_p], None),
            'randomx_calculate_hash': ([C.c_void_p, C.c_void_p, C.c_size_t, C.c_void_p], None),
        }
        for name, (args, result) in signatures.items():
            fn = getattr(self.lib, name); fn.argtypes = args; fn.restype = result
        self.seed = seed
        self.flags = self.lib.randomx_get_flags() & ~128  # rx/0, never RandomX v2
        cache = self.lib.randomx_alloc_cache(self.flags)
        assert cache, 'RandomX cache allocation'
        self.dataset = None
        try:
            seed_bytes = bytes.fromhex(seed)
            self.lib.randomx_init_cache(cache, seed_bytes, len(seed_bytes))
            self.dataset = self.lib.randomx_alloc_dataset(0)
            assert self.dataset, 'RandomX dataset allocation'
            self.lib.randomx_init_dataset(self.dataset, cache, 0, self.lib.randomx_dataset_item_count())
        finally:
            self.lib.randomx_release_cache(cache)
    def vm(self):
        vm = self.lib.randomx_create_vm(self.flags | 4, None, self.dataset)
        assert vm
        return vm
    def digest(self, vm, blob):
        result = C.create_string_buffer(32)
        self.lib.randomx_calculate_hash(vm, bytes(blob), len(blob), result)
        return result.raw
    def close(self):
        self.lib.randomx_release_dataset(self.dataset)

class Miner:
    def __init__(self, port, name):
        self.port, self.name = port, name
        self.sock = socket.create_connection(('127.0.0.1', port), timeout=5)
        self.sock.settimeout(None)
        self.lock = threading.Condition()
        self.send_lock = threading.Lock()
        self.job = None; self.responses = {}; self.seq = 1; self.closed = False
        self.error = None; self.hashes = 0; self.accepted = []; self.attempts = []; self.duplicate = None
        self.reader = threading.Thread(target=self.read, daemon=True); self.reader.start()
        self.send({'id': 1, 'method': 'login', 'params': {'login': name + '+1000', 'pass': 'x', 'agent': 'meownero-local-test'}})
        res = self.response(1)
        assert res.get('result', {}).get('status') == 'OK', res
        self.rpc_id = res['result']['id']
    def send(self, value):
        with self.send_lock: self.sock.sendall(json.dumps(value).encode() + b'\n')
    def read(self):
        try:
            with self.sock.makefile('rb') as stream:
                for line in stream:
                    value = json.loads(line)
                    with self.lock:
                        if value.get('method') == 'job': self.job = value['params']
                        elif 'id' in value:
                            self.responses[value['id']] = value
                            if isinstance(value.get('result'), dict) and 'job' in value['result']:
                                self.job = value['result']['job']
                        self.lock.notify_all()
        except Exception as e:
            if not self.closed: self.error = repr(e)
        finally:
            with self.lock:
                self.closed = True; self.lock.notify_all()
    def response(self, ident, timeout=60):
        end = time.monotonic() + timeout
        with self.lock:
            while ident not in self.responses:
                assert not self.closed, ('stratum closed', self.name, self.error)
                left = end - time.monotonic(); assert left > 0, ('stratum response timeout', ident)
                self.lock.wait(left)
            return self.responses.pop(ident)
    def submit(self, job, nonce, digest, duplicate=False):
        self.seq += 1
        self.send({'id': self.seq, 'method': 'submit', 'params': {'id': self.rpc_id, 'job_id': job['job_id'], 'nonce': nonce.hex(), 'result': digest.hex()}})
        response = self.response(self.seq)
        row = dict(job_id=job['job_id'], height=job['height'], nonce=nonce.hex(), hash=digest.hex(), response=response,
                   meets_100000=int.from_bytes(digest, 'little') * 100000 <= MAX_HASH)
        self.attempts.append(row)
        if response.get('result', {}).get('status') == 'OK':
            if not duplicate: self.accepted.append(row)
            if row['meets_100000'] and self.duplicate is None and not duplicate:
                self.duplicate = self.submit(job, nonce, digest, duplicate=True)
                assert self.duplicate.get('error'), 'duplicate high-difficulty share accepted'

        return response
    def mine(self, rx, stop):
        vm = rx.vm(); nonce = 0; current = None
        try:
            while not stop.is_set() and not self.closed:
                with self.lock: job = dict(self.job)
                assert job['algo'] == 'rx/0' and job['seed_hash'] == rx.seed, 'unsupported algorithm or epoch change'
                if job['job_id'] != current:
                    blob = bytearray.fromhex(job['blob']); current = job['job_id']; nonce = 0
                    offset = 0
                    for _ in range(3):
                        while blob[offset] & 128: offset += 1
                        offset += 1
                    nonce_offset = offset + 32
                    target_bytes = bytes.fromhex(job['target'])
                    target = int.from_bytes(target_bytes, 'little')
                    # Match upstream stratum's short-target expansion exactly.
                    if len(target_bytes) == 4: target = ((1 << 64) - 1) // (((1 << 32) - 1) // target)
                    assert len(target_bytes) in (4, 8)
                nonce_bytes = nonce.to_bytes(4, 'little')
                blob[nonce_offset:nonce_offset+4] = nonce_bytes
                digest = rx.digest(vm, blob); self.hashes += 1; nonce += 1
                if int.from_bytes(digest[24:], 'little') < target:
                    self.submit(job, nonce_bytes, digest)
                if nonce == 1 << 32: raise RuntimeError('nonce range exhausted')
        except Exception as e:
            self.error = repr(e); stop.set()
        finally: rx.lib.randomx_destroy_vm(vm)
    def close(self):
        self.closed = True
        try: self.sock.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.sock.close(); self.reader.join(timeout=5)
