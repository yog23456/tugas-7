# tahap3_verifikasi.py
# Tahap 3: Verifikasi Konsistensi Data
# Menjalankan ulang kedua sistem dan memverifikasi hasilnya secara detail

import threading
import time
import random
import redis
from collections import Counter
from config import (
    REDIS_HOST, REDIS_PORT, REDIS_DB,
    TOTAL_TIKET, JUMLAH_REQUEST,
    LOCK_NAME, LOCK_TIMEOUT,
    KEY_SISA_TIKET, KEY_LOG_PEMBELI
)

r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB, decode_responses=True)


# ──────────────────────────────────────────────────────────────
# Versi TANPA LOCK (Race Condition)
# ──────────────────────────────────────────────────────────────
def simulasi_tanpa_lock():
    sisa_tiket = TOTAL_TIKET
    pembeli = []
    lock_log = threading.Lock()

    def beli(user_id):
        nonlocal sisa_tiket
        if sisa_tiket > 0:
            time.sleep(random.uniform(0.001, 0.005))
            sisa_tiket -= 1
            with lock_log:
                pembeli.append(user_id)

    threads = [threading.Thread(target=beli, args=(f"user_{i}",)) for i in range(JUMLAH_REQUEST)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    return sisa_tiket, pembeli


# ──────────────────────────────────────────────────────────────
# Versi DENGAN REDIS LOCK
# ──────────────────────────────────────────────────────────────
def acquire_lock(token):
    return r.set(LOCK_NAME, token, nx=True, ex=LOCK_TIMEOUT)

def release_lock(token):
    lua = "if redis.call('get',KEYS[1])==ARGV[1] then return redis.call('del',KEYS[1]) else return 0 end"
    r.eval(lua, 1, LOCK_NAME, token)

def simulasi_dengan_lock():
    import uuid

    r.set(KEY_SISA_TIKET, TOTAL_TIKET)
    r.delete(KEY_LOG_PEMBELI)
    r.delete(LOCK_NAME)

    def beli(user_id):
        token = str(uuid.uuid4())
        for _ in range(100):
            if acquire_lock(token):
                break
            time.sleep(0.01)
        else:
            return

        try:
            sisa = int(r.get(KEY_SISA_TIKET) or 0)
            if sisa > 0:
                time.sleep(random.uniform(0.001, 0.003))
                r.decr(KEY_SISA_TIKET)
                r.rpush(KEY_LOG_PEMBELI, user_id)
        finally:
            release_lock(token)

    threads = [threading.Thread(target=beli, args=(f"user_{i}",)) for i in range(JUMLAH_REQUEST)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    sisa_akhir = int(r.get(KEY_SISA_TIKET) or 0)
    pembeli = r.lrange(KEY_LOG_PEMBELI, 0, -1)
    return sisa_akhir, pembeli


# ──────────────────────────────────────────────────────────────
# Fungsi Analisis Konsistensi
# ──────────────────────────────────────────────────────────────
def analisis(label, sisa_akhir, pembeli, stok_awal):
    print(f"\n  {'─'*50}")
    print(f"  📋 Verifikasi: {label}")
    print(f"  {'─'*50}")

    terjual = len(pembeli)
    ekspektasi_sisa = stok_awal - terjual

    # Cek 1: sisa_tiket tidak negatif
    test1 = sisa_akhir >= 0
    print(f"  {'✅' if test1 else '❌'} [Test 1] sisa_tiket tidak negatif: {sisa_akhir}")

    # Cek 2: Tidak ada oversold
    test2 = terjual <= stok_awal
    print(f"  {'✅' if test2 else '❌'} [Test 2] Tiket terjual ({terjual}) ≤ Stok ({stok_awal})")

    # Cek 3: sisa_tiket konsisten dengan log
    test3 = sisa_akhir == ekspektasi_sisa
    print(f"  {'✅' if test3 else '❌'} [Test 3] Konsistensi: sisa={sisa_akhir}, ekspektasi={ekspektasi_sisa}")

    # Cek 4: Setiap tiket hanya dimiliki satu user (tidak duplikat)
    counter = Counter(pembeli)
    duplikat = {u: c for u, c in counter.items() if c > 1}
    test4 = len(duplikat) == 0
    print(f"  {'✅' if test4 else '❌'} [Test 4] Tidak ada duplikat pembeli: {len(duplikat)} duplikat")
    if duplikat:
        for u, c in list(duplikat.items())[:5]:
            print(f"           → {u} membeli {c}x")

    # Ringkasan
    semua_pass = all([test1, test2, test3, test4])
    print(f"\n  Hasil: {'✅ SEMUA TEST PASS - DATA KONSISTEN' if semua_pass else '❌ ADA TEST GAGAL - DATA TIDAK KONSISTEN'}")

    return semua_pass


# ──────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────
def main():
    print("=" * 60)
    print("  TAHAP 3: VERIFIKASI KONSISTENSI DATA")
    print("=" * 60)
    print(f"  Stok Tiket Awal : {TOTAL_TIKET}")
    print(f"  Jumlah Request  : {JUMLAH_REQUEST} concurrent users")
    print("=" * 60)

    try:
        r.ping()
    except redis.ConnectionError:
        print("  ❌ ERROR: Tidak bisa connect ke Redis!")
        return

    # ── Jalankan Simulasi Tanpa Lock ──
    print("\n  🔄 Menjalankan simulasi TANPA LOCK...")
    sisa1, pembeli1 = simulasi_tanpa_lock()
    hasil1 = analisis("TANPA LOCK (Race Condition)", sisa1, pembeli1, TOTAL_TIKET)

    # ── Jalankan Simulasi Dengan Lock ──
    print("\n  🔄 Menjalankan simulasi DENGAN REDIS LOCK...")
    sisa2, pembeli2 = simulasi_dengan_lock()
    hasil2 = analisis("DENGAN REDIS MUTEX (Solusi)", sisa2, pembeli2, TOTAL_TIKET)

    # ── Perbandingan ──
    print()
    print("=" * 60)
    print("  PERBANDINGAN KONSISTENSI")
    print("=" * 60)
    print(f"  {'Metode':<30} {'sisa_tiket':>12} {'Terjual':>8} {'Konsisten':>10}")
    print(f"  {'─'*60}")
    print(f"  {'Tanpa Lock':<30} {sisa1:>12} {len(pembeli1):>8} {'✅' if hasil1 else '❌':>10}")
    print(f"  {'Redis Mutex':<30} {sisa2:>12} {len(pembeli2):>8} {'✅' if hasil2 else '❌':>10}")

    print()
    print("  📌 IDENTIFIKASI CRITICAL SECTION:")
    print("     Fungsi  : beli_tiket() / beli_tiket_aman()")
    print("     Baris   : if sisa_tiket > 0: ... sisa_tiket -= 1")
    print("     Masalah : Read-Modify-Write bukan operasi atomic")
    print("     Solusi  : Redis SET NX memastikan hanya 1 thread")
    print("               yang bisa masuk critical section sekaligus")
    print("=" * 60)


if __name__ == "__main__":
    main()
