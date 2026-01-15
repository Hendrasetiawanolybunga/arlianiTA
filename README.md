# 📖 PANDUAN PENGGUNAAN SISTEM PRODUKSI TAHU & TEMPE

## 🛑 BAGIAN 1: CARA MENYALAKAN PROGRAM

1. **Buka Folder:** Masuk ke folder hasil ekstrak ZIP.
2. **Jalankan Aplikasi:** Klik kanan di area kosong, pilih **"Open in Terminal"**, ketik:
```bash
python manage.py runserver

```


3. **Buka Web:** Jalankan Google Chrome, ketik: `http://127.0.0.1:8000/`

---

## 🔗 BAGIAN 2: DAFTAR ALAMAT AKSES (URL)

Berikan rincian ini kepada klien agar mereka tahu harus ke mana:

| Pengguna | Alamat Website (URL) | Kegunaan |
| --- | --- | --- |
| **Admin (Owner)** | `http://127.0.0.1:8000/admin/` | Mengatur stok, harga, dan melihat laporan. |
| **Karyawan** | `http://127.0.0.1:8000/karyawan/login/` | Mencatat pemakaian bahan baku dan hasil produksi. |
| **Pelanggan** | `http://127.0.0.1:8000/customer/login/` | Memesan tahu/tempe secara eceran atau grosir. |

---

## ⚙️ BAGIAN 3: PANDUAN DATA MASTER (ADMIN)

Ini adalah kunci agar **Konversi Otomatis** berjalan. Admin wajib masuk ke `http://127.0.0.1:8000/admin/` lalu ke menu **Produk**:

* **Bahan Baku (Contoh: Ragi):**
* **Satuan:** `kg` (Ini satuan di gudang).
* **Satuan Produksi:** `gram` (Ini satuan yang akan muncul di HP karyawan).
* **Rasio Konversi:** `1000` (Artinya 1 kg adalah 1000 gram).


* **Produk Jadi (Contoh: Tahu):**
* **Satuan Eceran:** `potong`.
* **Satuan Grosir:** `papan`.
* **Konversi Grosir:** `60` (Artinya 1 papan isinya 60 potong).



---

## 🚨 BAGIAN 4: MENGENAL MODAL & ALERT (NOTIFIKASI)

### 1. Apa itu "Modal"?

Saat karyawan klik tombol **"Tambah Produksi"**, akan muncul kotak putih di tengah layar yang menutupi latar belakang. Inilah yang disebut **Modal**.

* **Cara Pakai:** Isi semua kolom di dalam kotak tersebut, lalu klik "Simpan". Jika ingin batal, klik tombol silang (x) atau klik di luar kotak.

### 2. Apa itu "Alert" (Pesan Peringatan)?

Setelah menekan tombol simpan, perhatikan bagian atas layar. Akan muncul kotak pesan otomatis:

* **Warna Hijau (Sukses):** "Produk Berhasil Dicatat!". Artinya stok sudah otomatis terpotong.
* **Warna Merah (Gagal/Bahaya):** "Stok Kedelai Tidak Mencukupi!". Artinya Admin harus belanja bahan baku dulu karena jumlah di gudang lebih sedikit dari yang mau dipakai.

---

## 👷 BAGIAN 5: TUGAS KARYAWAN (PROSES PRODUKSI)

1. Buka `http://127.0.0.1:8000/core/karyawan/login/`.
2. Masuk dengan User: `budi`, Pass: `password123`.
3. Klik **Tambah Produksi**.
4. Pilih **Bahan Baku**: Lihat ke kotak "Jumlah", label di sampingnya akan berubah otomatis (misal: dari 'kg' menjadi 'gram'). **Karyawan dilarang mengubah satuan, cukup isi angkanya saja.**
5. Klik **Simpan**.

---

## 🛍️ BAGIAN 6: TUGAS PELANGGAN (PEMESANAN)

1. Buka `http://127.0.0.1:8000/`.
2. Login dengan User: `andi`, Pass: `password123`.
3. **Pilih Satuan:** Saat belanja, pelanggan bisa memilih "Potong" atau "Papan".
4. **Harga Otomatis:** Jika pilih "Papan", harga akan langsung berubah ke harga grosir tanpa perlu dihitung manual.
5. **Bayar:** Setelah pesan, buka menu **Pesanan Saya**, lalu klik tombol **Upload Bukti** untuk mengirim foto transfer.

---

## ❓ HAL-HAL YANG PERLU DIINGAT (SDM RENDAH)

* **Jangan Gunakan Kalkulator:** Serahkan semua hitungan (gram ke kg atau papan ke potong) ke sistem.
* **Perhatikan Stok Minimum:** Jika di Dashboard Admin ada angka yang berwarna merah, artinya stok sudah kritis (mau habis).
* **Gunakan Google Chrome:** Disarankan menggunakan browser Chrome agar tampilan modal dan label otomatis berjalan lancar.
