# 🎫 Tugas #7 - Race Condition & Redis Mutex
**Metode:** Case Study Analysis & Architectural Design berbasis Mutex dan Semaphore  
**Platform:** Python + Redis (Distributed Lock via SET NX)

---

## 📁 Struktur File

```
tugas7/
├── config.py                  # Konfigurasi shared (host Redis, jumlah tiket, dll)
├── tahap1_race_condition.py   # Simulasi race condition TANPA locking
├── tahap2_redis_mutex.py      # Solusi dengan Redis Distributed Lock
├── tahap3_verifikasi.py       # Verifikasi konsistensi + perbandingan
├── tahap4_benchmark.py        # Benchmark performa kedua sistem
└── README.md                  # File ini
```

---

## ⚙️ Prerequisites

### 1. Redis harus berjalan di Docker
Pastikan container Redis sudah di-start di Docker Desktop (port **6379:6379**).  
Atau jalankan via terminal:
```bash
docker start redis
```

### 2. Install dependency Python
```bash
pip install redis
```

---

## 🚀 Cara Menjalankan

Jalankan **satu per satu** sesuai urutan tahap:

### Tahap 1 – Race Condition (Tanpa Lock)
```bash
python tahap1_race_condition.py
```
**Yang terjadi:** 500 thread concurrent membaca dan menulis `sisa_tiket` secara bersamaan tanpa proteksi. Hasilnya akan menunjukkan data tidak konsisten: tiket bisa terjual melebihi stok (oversold), atau `sisa_tiket` bernilai negatif.

---

### Tahap 2 – Solusi Redis Mutex
```bash
python tahap2_redis_mutex.py
```
**Yang terjadi:** Setiap thread harus mendapatkan **lock Redis (SET NX)** sebelum masuk ke critical section. Hanya 1 thread yang bisa memegang lock pada satu waktu. Hasil: data selalu konsisten, tidak ada oversold.

---

### Tahap 3 – Verifikasi Konsistensi
```bash
python tahap3_verifikasi.py
```
**Yang terjadi:** Menjalankan kedua sistem lalu memverifikasi:
- ✅ `sisa_tiket` tidak negatif
- ✅ Jumlah tiket terjual tidak melebihi stok
- ✅ Nilai `sisa_tiket` konsisten dengan log pembeli
- ✅ Tidak ada satu tiket yang dimiliki lebih dari satu user

---

### Tahap 4 – Benchmark Performa
```bash
python tahap4_benchmark.py
```
**Yang terjadi:** Membandingkan waktu eksekusi sistem tanpa lock vs dengan Redis Mutex (dijalankan 3x, diambil rata-rata), lalu menjelaskan mengapa overhead mutex itu worthwhile.

---

## 🧠 Konsep Kunci

### Race Condition
Terjadi ketika dua atau lebih thread mengakses data bersama secara bersamaan tanpa sinkronisasi. Pada kasus ini:
```
Thread A baca: sisa_tiket = 1  ─┐
Thread B baca: sisa_tiket = 1  ─┤  (bersamaan!)
Thread A tulis: sisa_tiket = 0 ─┘
Thread B tulis: sisa_tiket = 0     ← Harusnya -1, tapi B tidak tau A sudah beli!
```
→ 2 tiket terjual, padahal stok hanya 1. **Oversold!**

---

### Critical Section
Bagian kode yang mengakses shared resource dan harus dieksekusi oleh maksimal 1 thread:
```python
# ⚠️ CRITICAL SECTION
if sisa_tiket > 0:
    sisa_tiket -= 1
    tiket_terjual.append(user_id)
# ⚠️ END CRITICAL SECTION
```

---

### Redis SET NX sebagai Mutex (WAIT/P & SIGNAL/V)

**WAIT / P operation** – Mencoba mendapatkan lock:
```python
# SET lock_name token NX EX timeout
# NX = Set only if Not eXists (atomic!)
result = r.set("tiket_lock", token, nx=True, ex=10)
# Berhasil jika result = True (kita pemegang lock)
# Gagal jika result = None (ada thread lain yang memegang lock)
```

**SIGNAL / V operation** – Melepas lock:
```python
# Menggunakan Lua script agar atomic (check + delete sekaligus)
lua = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
end
"""
r.eval(lua, 1, "tiket_lock", token)
```

**Alur lengkap:**
```
Thread masuk
    │
    ▼
[WAIT/P] Coba SET NX
    │
    ├── Berhasil → Masuk Critical Section
    │       │
    │       ▼
    │   Baca & kurangi sisa_tiket
    │       │
    │       ▼
    │   [SIGNAL/V] Hapus lock
    │
    └── Gagal → Retry (tunggu 20ms, coba lagi)
```

---

### Mengapa Ada Overhead?
Redis Mutex menambahkan:
1. **Network latency** – Setiap lock/unlock = 1-2 round trip ke Redis
2. **Serialisasi** – Thread harus antri, tidak bisa paralel di critical section
3. **Retry polling** – Thread yang gagal mendapat lock harus menunggu

Namun overhead ini **wajib diterima** karena:
- Data yang salah = kerugian bisnis nyata (refund, komplain, reputasi)
- Overhead bersifat linear dan predictable
- Sistem yang benar > sistem yang cepat tapi salah

---

## 🔧 Konfigurasi

Edit `config.py` untuk menyesuaikan:
```python
TOTAL_TIKET = 100       # Jumlah stok tiket
JUMLAH_REQUEST = 500    # Jumlah concurrent request
LOCK_TIMEOUT = 10       # Batas waktu lock (detik) — mencegah deadlock
```

---

## 📊 Contoh Output yang Diharapkan

**Tahap 1 (Race Condition):**
```
Stok Tiket Awal : 100
Sisa Tiket      : -7     ← NEGATIF! Oversold
Total Terjual   : 107    ← Melebihi stok!
❌ MASALAH: sisa_tiket = -7 (NEGATIF! Oversold terjadi)
```

**Tahap 2 (Redis Mutex):**
```
Stok Tiket Awal : 100
Sisa Tiket      : 0      ← Tepat nol, habis terjual
Total Terjual   : 100    ← Sesuai stok
✅ KONSISTEN: sisa_tiket = 0 (tidak negatif)
```
