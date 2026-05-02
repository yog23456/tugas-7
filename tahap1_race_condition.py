# tahap1_race_condition.py
# Tahap 1: Pemodelan Kondisi Gagal (Race Condition)
# Simulasi 500 request concurrent TANPA locking → data akan tidak konsisten

import threading
import time
import random
from config import TOTAL_TIKET, JUMLAH_REQUEST

# ─────────────────────────────────────────────
# Variabel global (shared state tanpa proteksi)
# ─────────────────────────────────────────────
sisa_tiket = TOTAL_TIKET
tiket_terjual = []       # List pembeli yang berhasil beli tiket
lock_log = threading.Lock()  # Hanya untuk thread-safe logging (bukan untuk tiket!)

# Statistik
total_berhasil = 0
total_gagal = 0
total_oversold = 0


def beli_tiket(user_id):
    """
    Fungsi ini TIDAK menggunakan mutex/semaphore.
    Beberapa thread bisa masuk ke critical section secara bersamaan
    → Race condition: sisa_tiket bisa jadi negatif (oversold)
    """
    global sisa_tiket, total_berhasil, total_gagal, total_oversold

    # ⚠️  CRITICAL SECTION (tidak diproteksi) ⚠️
    # Thread lain bisa membaca dan menulis sisa_tiket di sini secara bersamaan!
    if sisa_tiket > 0:
        # Simulasi delay pemrosesan (memperparah race condition)
        time.sleep(random.uniform(0.001, 0.005))

        # Dua thread bisa sampai di sini dengan nilai sisa_tiket yang sama!
        sisa_tiket -= 1  # Non-atomic operation: read → modify → write

        with lock_log:
            tiket_terjual.append(user_id)
            total_berhasil += 1

        # Deteksi jika sudah oversold
        if sisa_tiket < 0:
            with lock_log:
                total_oversold += 1
            print(f"  ⚠️  OVERSOLD! User-{user_id} beli tiket, sisa_tiket = {sisa_tiket}")
    else:
        with lock_log:
            total_gagal += 1


def main():
    global sisa_tiket, total_berhasil, total_gagal, total_oversold

    print("=" * 60)
    print("  TAHAP 1: SIMULASI RACE CONDITION (Tanpa Locking)")
    print("=" * 60)
    print(f"  Stok Tiket Awal : {TOTAL_TIKET}")
    print(f"  Jumlah Request  : {JUMLAH_REQUEST} concurrent users")
    print(f"  Locking         : ❌ TIDAK ADA")
    print("=" * 60)
    print()

    # Reset state
    sisa_tiket = TOTAL_TIKET
    tiket_terjual.clear()
    total_berhasil = 0
    total_gagal = 0
    total_oversold = 0

    threads = []
    start_time = time.time()

    # Buat semua thread sekaligus (simulasi concurrent requests)
    for i in range(JUMLAH_REQUEST):
        t = threading.Thread(target=beli_tiket, args=(f"user_{i+1}",))
        threads.append(t)

    # Start semua thread hampir bersamaan
    for t in threads:
        t.start()

    # Tunggu semua thread selesai
    for t in threads:
        t.join()

    elapsed = time.time() - start_time

    # ─── Laporan Hasil ───
    print()
    print("=" * 60)
    print("  HASIL AKHIR")
    print("=" * 60)
    print(f"  Stok Tiket Awal        : {TOTAL_TIKET}")
    print(f"  Sisa Tiket (akhir)     : {sisa_tiket}")
    print(f"  Total Berhasil Beli    : {total_berhasil}")
    print(f"  Total Gagal (habis)    : {total_gagal}")
    print(f"  Duplikat / Oversold    : {total_oversold}")
    print(f"  Waktu Eksekusi         : {elapsed:.3f} detik")
    print()

    # Deteksi masalah konsistensi
    if sisa_tiket < 0:
        print(f"  ❌ MASALAH: sisa_tiket = {sisa_tiket} (NEGATIF! Oversold terjadi)")
    elif total_berhasil > TOTAL_TIKET:
        print(f"  ❌ MASALAH: {total_berhasil} tiket terjual padahal stok hanya {TOTAL_TIKET}!")
    else:
        print(f"  ✅ Tidak ada masalah terdeteksi (coba jalankan lagi)")

    # Cek duplikat pembeli
    duplikat = len(tiket_terjual) - len(set(tiket_terjual))
    if duplikat > 0:
        print(f"  ❌ MASALAH: Ada {duplikat} tiket terjual ke user yang sama!")

    print()
    print("  📌 CRITICAL SECTION ada di fungsi beli_tiket():")
    print("     Baris: if sisa_tiket > 0: ... sisa_tiket -= 1")
    print("     Tanpa mutex → multiple thread bisa masuk bersamaan!")
    print("=" * 60)

    return elapsed


if __name__ == "__main__":
    main()
