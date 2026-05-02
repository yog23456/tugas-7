# tahap4_benchmark.py
# Tahap 4: Analisis Performa
# Membandingkan kecepatan sistem TANPA lock vs DENGAN Redis Mutex
# dan menjelaskan mengapa overhead itu worthwhile

import threading
import time
import random
import redis
import uuid
from config import (
    REDIS_HOST, REDIS_PORT, REDIS_DB,
    TOTAL_TIKET, JUMLAH_REQUEST,
    LOCK_NAME, LOCK_TIMEOUT,
    KEY_SISA_TIKET, KEY_LOG_PEMBELI
)

r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB, decode_responses=True)

ULANGAN = 3  # Benchmark dijalankan beberapa kali untuk rata-rata


# ──────────────────────────────────────────────────────────────
# Benchmark: Tanpa Lock
# ──────────────────────────────────────────────────────────────
def benchmark_tanpa_lock():
    sisa_tiket = TOTAL_TIKET
    lock_log = threading.Lock()

    def beli(user_id):
        nonlocal sisa_tiket
        if sisa_tiket > 0:
            time.sleep(random.uniform(0.001, 0.005))
            sisa_tiket -= 1

    threads = [threading.Thread(target=beli, args=(f"u{i}",)) for i in range(JUMLAH_REQUEST)]
    start = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.perf_counter() - start
    return elapsed, sisa_tiket


# ──────────────────────────────────────────────────────────────
# Benchmark: Dengan Redis Lock
# ──────────────────────────────────────────────────────────────
def benchmark_dengan_lock():
    r.set(KEY_SISA_TIKET, TOTAL_TIKET)
    r.delete(KEY_LOG_PEMBELI)
    r.delete(LOCK_NAME)

    def beli(user_id):
        token = str(uuid.uuid4())
        for _ in range(100):
            if r.set(LOCK_NAME, token, nx=True, ex=LOCK_TIMEOUT):
                break
            time.sleep(0.01)
        else:
            return

        try:
            sisa = int(r.get(KEY_SISA_TIKET) or 0)
            if sisa > 0:
                time.sleep(random.uniform(0.001, 0.003))
                r.decr(KEY_SISA_TIKET)
        finally:
            lua = "if redis.call('get',KEYS[1])==ARGV[1] then return redis.call('del',KEYS[1]) else return 0 end"
            r.eval(lua, 1, LOCK_NAME, token)

    threads = [threading.Thread(target=beli, args=(f"u{i}",)) for i in range(JUMLAH_REQUEST)]
    start = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.perf_counter() - start
    sisa_akhir = int(r.get(KEY_SISA_TIKET) or 0)
    return elapsed, sisa_akhir


# ──────────────────────────────────────────────────────────────
# Main Benchmark
# ──────────────────────────────────────────────────────────────
def main():
    print("=" * 60)
    print("  TAHAP 4: ANALISIS PERFORMA & BENCHMARK")
    print("=" * 60)
    print(f"  Stok Tiket Awal : {TOTAL_TIKET}")
    print(f"  Jumlah Request  : {JUMLAH_REQUEST} concurrent users")
    print(f"  Ulangan         : {ULANGAN}x (diambil rata-rata)")
    print(f"  Redis           : {REDIS_HOST}:{REDIS_PORT}")
    print("=" * 60)

    try:
        r.ping()
    except redis.ConnectionError:
        print("  ❌ ERROR: Redis tidak tersambung!")
        return

    hasil_tanpa_lock = []
    hasil_dengan_lock = []

    # ── Jalankan Benchmark Berulang ──
    for run in range(1, ULANGAN + 1):
        print(f"\n  🔄 Run #{run}/{ULANGAN}")

        print(f"     Menjalankan TANPA LOCK...", end=" ", flush=True)
        t1, s1 = benchmark_tanpa_lock()
        print(f"{t1:.3f}s (sisa_tiket={s1})")
        hasil_tanpa_lock.append(t1)

        time.sleep(0.5)  # jeda antar run

        print(f"     Menjalankan DENGAN LOCK...", end=" ", flush=True)
        t2, s2 = benchmark_dengan_lock()
        print(f"{t2:.3f}s (sisa_tiket={s2})")
        hasil_dengan_lock.append(t2)

        time.sleep(0.5)

    # ── Hitung Rata-rata ──
    avg_tanpa = sum(hasil_tanpa_lock) / len(hasil_tanpa_lock)
    avg_dengan = sum(hasil_dengan_lock) / len(hasil_dengan_lock)
    overhead = ((avg_dengan - avg_tanpa) / avg_tanpa) * 100
    overhead_abs = avg_dengan - avg_tanpa

    # ── Laporan Performa ──
    print()
    print("=" * 60)
    print("  HASIL BENCHMARK")
    print("=" * 60)
    print(f"  {'Metode':<28} {'Rata-rata':>10} {'Min':>8} {'Max':>8}")
    print(f"  {'─'*56}")
    print(f"  {'Tanpa Lock (Tidak Aman)':<28} {avg_tanpa:>9.3f}s {min(hasil_tanpa_lock):>7.3f}s {max(hasil_tanpa_lock):>7.3f}s")
    print(f"  {'Redis Mutex (Aman)':<28} {avg_dengan:>9.3f}s {min(hasil_dengan_lock):>7.3f}s {max(hasil_dengan_lock):>7.3f}s")
    print()
    print(f"  ⏱️  Overhead Mutex    : +{overhead_abs:.3f}s ({overhead:+.1f}%)")

    print()
    print("=" * 60)
    print("  ANALISIS: MENGAPA OVERHEAD WORTHWHILE?")
    print("=" * 60)
    print("""
  1. INTEGRITAS DATA (Paling Kritis)
     Tanpa mutex: sisa_tiket bisa negatif → tiket terjual
     melebihi stok (oversold). Ini kerugian bisnis nyata.
     Dengan mutex: sisa_tiket selalu ≥ 0, setiap tiket
     hanya dimiliki satu pembeli. Data 100% konsisten.

  2. SUMBER OVERHEAD MUTEX
     a) Network round-trip ke Redis (~0.1-2ms per operasi)
     b) Serialisasi request (hanya 1 thread di critical section)
     c) Retry polling saat lock sedang dipegang thread lain
     d) Lua script evaluation untuk atomic release

  3. TRADE-OFF YANG DITERIMA
     • Overhead ~beberapa detik vs. eksekusi ribuan tiket
     • Overhead ini LINEAR & PREDICTABLE (bisa di-scale)
     • Tanpa mutex: hemat waktu tapi data rusak = tidak
       bisa dipakai sama sekali (false economy)

  4. OPTIMASI JIKA PERLU
     • Gunakan Redis Pipeline untuk batch operasi
     • Tuning retry_delay (lebih kecil = lebih agresif)
     • Gunakan Redlock (multi-node) untuk high availability
     • Pertimbangkan queue-based approach (RabbitMQ) jika
       throughput lebih penting dari latensi

  KESIMPULAN:
  Overhead mutex adalah BIAYA YANG WAJIB DIBAYAR untuk
  menjamin correctness. Sistem yang cepat tapi salah
  jauh lebih berbahaya dari sistem yang sedikit lebih
  lambat tapi benar.
""")
    print("=" * 60)


if __name__ == "__main__":
    main()
