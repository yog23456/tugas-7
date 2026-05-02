# tahap2_redis_mutex.py
# Tahap 2: Implementasi Mutual Exclusion dengan Redis SET NX
# Menggunakan Redis sebagai Distributed Lock (Mutex)
# Hanya SATU thread yang bisa masuk critical section pada satu waktu

import threading
import time
import random
import redis
from config import (
    REDIS_HOST, REDIS_PORT, REDIS_DB,
    TOTAL_TIKET, JUMLAH_REQUEST,
    LOCK_NAME, LOCK_TIMEOUT,
    KEY_SISA_TIKET, KEY_LOG_PEMBELI
)

# ─────────────────────────────────────────────
# Koneksi ke Redis
# ─────────────────────────────────────────────
r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB, decode_responses=True)

# Statistik (thread-safe dengan lock lokal)
_stats_lock = threading.Lock()
total_berhasil = 0
total_gagal = 0
total_timeout = 0


def acquire_lock(lock_name: str, timeout: int = LOCK_TIMEOUT) -> str | None:
    """
    WAIT / P operation (seperti semaphore)
    Mencoba mendapatkan distributed lock via Redis SET NX
    
    SET NX = SET if Not eXists → atomic operation
    Hanya berhasil jika key belum ada (tidak ada yang memegang lock)
    
    Returns: lock_token jika berhasil, None jika gagal
    """
    import uuid
    lock_token = str(uuid.uuid4())  # Token unik per thread

    # SET lock_name lock_token NX EX timeout
    # NX = only set if not exists (atomic check-and-set)
    # EX = expire in N seconds (auto-release jika crash / deadlock prevention)
    result = r.set(lock_name, lock_token, nx=True, ex=timeout)

    return lock_token if result else None


def release_lock(lock_name: str, lock_token: str) -> bool:
    """
    SIGNAL / V operation (seperti semaphore)
    Melepas lock hanya jika token cocok (mencegah release lock milik thread lain)
    Menggunakan Lua script untuk atomic check-and-delete
    """
    lua_script = """
    if redis.call('get', KEYS[1]) == ARGV[1] then
        return redis.call('del', KEYS[1])
    else
        return 0
    end
    """
    result = r.eval(lua_script, 1, lock_name, lock_token)
    return result == 1


def beli_tiket_aman(user_id: str):
    """
    Versi AMAN dengan Redis Distributed Lock.
    
    Alur:
    1. Wait/P: Coba dapatkan lock (blocking dengan retry)
    2. Critical Section: Baca dan kurangi sisa_tiket
    3. Signal/V: Lepas lock
    """
    global total_berhasil, total_gagal, total_timeout

    max_retry = 50
    retry_delay = 0.02  # 20ms antar retry

    lock_token = None
    for attempt in range(max_retry):
        # ── WAIT / P ──────────────────────────────────────
        lock_token = acquire_lock(LOCK_NAME)
        if lock_token:
            break
        # Lock sedang dipegang thread lain → tunggu dan coba lagi
        time.sleep(retry_delay)
    else:
        # Gagal dapat lock setelah max_retry
        with _stats_lock:
            total_timeout += 1
        print(f"  ⚠️  {user_id}: Timeout menunggu lock!")
        return

    try:
        # ── CRITICAL SECTION ──────────────────────────────
        # Hanya SATU thread yang bisa masuk sini pada satu waktu!
        sisa = int(r.get(KEY_SISA_TIKET) or 0)

        if sisa > 0:
            # Simulasi delay pemrosesan (aman karena sudah di dalam lock)
            time.sleep(random.uniform(0.001, 0.003))

            # Kurangi tiket secara atomic di Redis
            r.decr(KEY_SISA_TIKET)
            r.rpush(KEY_LOG_PEMBELI, user_id)

            with _stats_lock:
                total_berhasil += 1
        else:
            with _stats_lock:
                total_gagal += 1
        # ── END CRITICAL SECTION ──────────────────────────

    finally:
        # ── SIGNAL / V ────────────────────────────────────
        # Selalu lepas lock meski terjadi error (pakai finally)
        if lock_token:
            release_lock(LOCK_NAME, lock_token)


def main():
    global total_berhasil, total_gagal, total_timeout

    print("=" * 60)
    print("  TAHAP 2: SOLUSI REDIS MUTEX (SET NX Distributed Lock)")
    print("=" * 60)
    print(f"  Stok Tiket Awal : {TOTAL_TIKET}")
    print(f"  Jumlah Request  : {JUMLAH_REQUEST} concurrent users")
    print(f"  Locking         : ✅ Redis SET NX (Distributed Mutex)")
    print(f"  Redis           : {REDIS_HOST}:{REDIS_PORT}")
    print("=" * 60)
    print()

    # Cek koneksi Redis
    try:
        r.ping()
        print("  ✅ Koneksi Redis berhasil!")
    except redis.ConnectionError:
        print("  ❌ ERROR: Tidak bisa connect ke Redis!")
        print(f"     Pastikan Redis berjalan di {REDIS_HOST}:{REDIS_PORT}")
        return None

    # Reset state di Redis
    r.set(KEY_SISA_TIKET, TOTAL_TIKET)
    r.delete(KEY_LOG_PEMBELI)
    r.delete(LOCK_NAME)
    total_berhasil = 0
    total_gagal = 0
    total_timeout = 0

    print(f"  🔄 State Redis di-reset: sisa_tiket = {TOTAL_TIKET}")
    print()

    threads = []
    start_time = time.time()

    # Buat semua thread concurrent
    for i in range(JUMLAH_REQUEST):
        t = threading.Thread(target=beli_tiket_aman, args=(f"user_{i+1}",))
        threads.append(t)

    # Start semua thread hampir bersamaan
    for t in threads:
        t.start()

    # Tunggu semua thread selesai
    for t in threads:
        t.join()

    elapsed = time.time() - start_time

    # Baca nilai akhir dari Redis
    sisa_akhir = int(r.get(KEY_SISA_TIKET) or 0)
    total_pembeli = r.llen(KEY_LOG_PEMBELI)

    # ─── Laporan Hasil ───
    print()
    print("=" * 60)
    print("  HASIL AKHIR")
    print("=" * 60)
    print(f"  Stok Tiket Awal        : {TOTAL_TIKET}")
    print(f"  Sisa Tiket (Redis)     : {sisa_akhir}")
    print(f"  Total Berhasil Beli    : {total_berhasil}")
    print(f"  Total Gagal (habis)    : {total_gagal}")
    print(f"  Total Timeout Lock     : {total_timeout}")
    print(f"  Log Pembeli (Redis)    : {total_pembeli} entri")
    print(f"  Waktu Eksekusi         : {elapsed:.3f} detik")
    print()

    # Verifikasi konsistensi
    if sisa_akhir >= 0 and total_berhasil <= TOTAL_TIKET:
        print(f"  ✅ KONSISTEN: sisa_tiket = {sisa_akhir} (tidak negatif)")
        print(f"  ✅ AMAN: Hanya {total_berhasil} tiket terjual dari stok {TOTAL_TIKET}")
    else:
        print(f"  ❌ MASALAH: sisa_tiket = {sisa_akhir}")

    print()
    print("  📌 CRITICAL SECTION di fungsi beli_tiket_aman():")
    print("     Baris: sisa = r.get(...) → r.decr(KEY_SISA_TIKET)")
    print("     Diproteksi oleh Redis SET NX Lock ✅")
    print()
    print("  📌 Alur Mutex:")
    print("     WAIT/P  → acquire_lock() menggunakan SET NX")
    print("     SIGNAL/V → release_lock() menggunakan Lua atomic delete")
    print("=" * 60)

    return elapsed


if __name__ == "__main__":
    main()
