from django.db import models, transaction
from django.db.models import Sum
from django.core.exceptions import ValidationError
# Create your models here.


class Admin(models.Model):
    idAdmin = models.AutoField(primary_key=True)
    namaLengkap = models.CharField(max_length=50)
    username = models.CharField(max_length=50, unique=True)
    password = models.CharField(max_length=255)

    class Meta:
        db_table = 'admin'
        verbose_name = 'Admin'
        verbose_name_plural = 'Admin'

    class Admin:
        verbose_name = 'Admin'
        verbose_name_plural = 'Admin'  # Menghilangkan pluralisasi default

    def save(self, *args, **kwargs):
        # Save password as plain text without hashing
        super().save(*args, **kwargs)

    def __str__(self):
        return self.username


class Karyawan(models.Model):
    idKaryawan = models.AutoField(primary_key=True)
    nama = models.CharField(max_length=255)
    username = models.CharField(max_length=50, unique=True)
    password = models.CharField(max_length=255)

    class Meta:
        db_table = 'karyawan'
        verbose_name = 'Karyawan'
        verbose_name_plural = 'Karyawan'

    class Admin:
        verbose_name = 'Karyawan'
        verbose_name_plural = 'Karyawan'  # Menghilangkan pluralisasi default

    def save(self, *args, **kwargs):
        # Save password as plain text without hashing
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nama


class BahanBaku(models.Model):
    idBahanBaku = models.AutoField(primary_key=True)
    nama = models.CharField(max_length=50)
    stok = models.FloatField(default=0.0)
    stok_minimum = models.FloatField(
        default=10.0, help_text="Batas stok bahan baku untuk peringatan")
    satuan = models.CharField(max_length=20)  # kg, liter, gram, etc.
    harga = models.IntegerField()  # Price per unit
    foto = models.ImageField(
        upload_to='bahan_baku_images/', null=True, blank=True)

    class Meta:
        db_table = 'bahan_baku'
        verbose_name = 'Bahan Baku'
        verbose_name_plural = 'Bahan Baku'

    class Admin:
        verbose_name = 'Bahan Baku'
        verbose_name_plural = 'Bahan Baku'

    def __str__(self):
        return self.nama


class Produk(models.Model):
    idProduk = models.AutoField(primary_key=True)
    namaProduk = models.CharField(max_length=50)
    harga = models.IntegerField()
    stok = models.IntegerField()
    stok_minimum = models.IntegerField(
        default=10, help_text="Batas stok untuk memicu peringatan")
    satuan = models.CharField(max_length=20)  # piece, pack, etc.
    isi_per_kemasan = models.IntegerField(
        default=1, help_text="Jumlah satuan dasar dalam satu kemasan (misal: 1 papan = 6 potong)")
    foto = models.ImageField(upload_to='produk_images/', null=True, blank=True)
    # Description field for the product
    keterangan = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'produk'
        verbose_name = 'Produk'
        verbose_name_plural = 'Produk'

    class Admin:
        verbose_name = 'Produk'
        verbose_name_plural = 'Produk'  # Menghilangkan pluralisasi default

    def __str__(self):
        return f"{self.namaProduk} ({self.satuan})"

    def clean(self):
        # Validate that stock and minimum stock are integers (should always be since they're IntegerField)
        if self.stok < 0:
            raise ValidationError('Stok tidak boleh negatif.')
        if self.stok_minimum < 0:
            raise ValidationError('Stok minimum tidak boleh negatif.')
        if self.isi_per_kemasan < 1:
            raise ValidationError('Isi per kemasan harus minimal 1.')

    @property
    def stok_display(self):
        """Return integer for finished goods (already integer, but for consistency)"""
        return self.stok

    def get_display_name_with_isi(self):
        """Return product name with isi information for display"""
        if self.isi_per_kemasan > 1:
            return f"{self.namaProduk} ({self.isi_per_kemasan} {self.satuan})"
        return self.namaProduk


class Produksi(models.Model):
    idProduksi = models.AutoField(primary_key=True)
    tanggalProduksi = models.DateField()
    jenisHasil = models.CharField(max_length=50, choices=[
                                  ('Tahu', 'Tahu'), ('Tempe', 'Tempe')])
    jumlahHasil = models.IntegerField()
    satuanHasil = models.CharField(max_length=20)
    keterangan = models.TextField(blank=True, null=True)
    idKaryawan = models.ForeignKey(Karyawan, on_delete=models.CASCADE)

    class Meta:
        db_table = 'produksi'
        verbose_name = 'Produksi'
        verbose_name_plural = 'Produksi'

    class Admin:
        verbose_name = 'Produksi'
        verbose_name_plural = 'Produksi'  # Menghilangkan pluralisasi default

    def save(self, *args, **kwargs):
        # Check if this is an update to an existing record
        is_update = self.pk is not None

        # Get the old quantity if this is an update
        old_jumlah = 0
        if is_update:
            old_instance = Produksi.objects.get(pk=self.pk)
            old_jumlah = old_instance.jumlahHasil

        super().save(*args, **kwargs)

        # Update product stock after saving
        # Use both jenisHasil and satuanHasil to ensure we get/create the correct product
        if self.jenisHasil == 'Tahu':
            produk, created = Produk.objects.get_or_create(
                namaProduk=self.jenisHasil,
                satuan=self.satuanHasil,
                defaults={
                    'harga': 5000,  # Default price for eceran (6 potong)
                    'stok': 0,
                    'isi_per_kemasan': 1,
                    'stok_minimum': 10,
                }
            )
        elif self.jenisHasil == 'Tempe':
            produk, created = Produk.objects.get_or_create(
                namaProduk=self.jenisHasil,
                satuan=self.satuanHasil,
                defaults={
                    'harga': 5000,  # Default price for eceran (2 batang)
                    'stok': 0,
                    'isi_per_kemasan': 1,
                    'stok_minimum': 10,
                }
            )

        # Adjust stock based on the difference
        stock_difference = int(self.jumlahHasil) - int(old_jumlah)
        produk.stok += stock_difference
        produk.save()

    def __str__(self):
        return f"Produksi {self.jenisHasil} oleh {self.idKaryawan}"


class DetailProduksi(models.Model):
    idDetail = models.AutoField(primary_key=True)
    idBahanBaku = models.ForeignKey(BahanBaku, on_delete=models.CASCADE)
    jumlahBahanTerpakai = models.FloatField()
    idProduksi = models.ForeignKey(Produksi, on_delete=models.CASCADE)

    class Meta:
        db_table = 'detail_produksi'
        verbose_name = 'Detail Produksi'
        verbose_name_plural = 'Detail Produksi'

    class Admin:
        verbose_name = 'Detail Produksi'
        verbose_name_plural = 'Detail Produksi'  # Menghilangkan pluralisasi default

    def clean(self):
        # Dapatkan jumlah lama jika sedang update
        old_jumlah = 0
        if self.pk:
            try:
                old_jumlah = DetailProduksi.objects.get(
                    pk=self.pk).jumlahBahanTerpakai
            except DetailProduksi.DoesNotExist:
                old_jumlah = 0

        # Hitung stok yang akan digunakan/berubah
        try:
            current_amount = float(
                self.jumlahBahanTerpakai) if self.jumlahBahanTerpakai else 0
            old_amount = float(old_jumlah) if old_jumlah else 0
            stok_yang_dibutuhkan = current_amount - old_amount
        except (ValueError, TypeError):
            raise ValidationError("Jumlah bahan terpakai harus berupa angka.")

        # Cek hanya jika produk adalah Bahan Baku
        if stok_yang_dibutuhkan > self.idBahanBaku.stok:
            raise ValidationError(
                f"Stok {self.idBahanBaku.nama} (Stok: {self.idBahanBaku.stok}) tidak mencukupi untuk bahan terpakai {self.jumlahBahanTerpakai}."
            )
        super().clean()

    def save(self, *args, **kwargs):
        # Call clean method before saving
        self.clean()

        # Check if this is an update to an existing record
        is_update = self.pk is not None

        # Get the old quantity if this is an update
        old_jumlah = 0
        if is_update:
            try:
                old_instance = DetailProduksi.objects.get(pk=self.pk)
                old_jumlah = old_instance.jumlahBahanTerpakai
            except DetailProduksi.DoesNotExist:
                old_jumlah = 0

        # Use atomic transaction to ensure data integrity
        with transaction.atomic():
            super().save(*args, **kwargs)

            # Adjust stock based on the difference
            try:
                current_amount = float(
                    self.jumlahBahanTerpakai) if self.jumlahBahanTerpakai else 0
                old_amount = float(old_jumlah) if old_jumlah else 0
                stock_difference = current_amount - old_amount
            except (ValueError, TypeError):
                # If conversion fails, use 0 as default
                stock_difference = 0

            # Reduce stock of raw materials
            self.idBahanBaku.stok -= stock_difference
            self.idBahanBaku.save()

    def __str__(self):
        return f"Detail Produksi {self.idProduksi}"

    def get_satuan(self):
        """Return the unit for this detail"""
        return self.idBahanBaku.satuan


class Pelanggan(models.Model):
    idPelanggan = models.AutoField(primary_key=True)
    namaPelanggan = models.CharField(max_length=50)
    alamat = models.TextField()
    noTelp = models.CharField(max_length=15)
    username = models.CharField(max_length=50, unique=True)
    password = models.CharField(max_length=255)

    class Meta:
        db_table = 'pelanggan'
        verbose_name = 'Pelanggan'
        verbose_name_plural = 'Pelanggan'

    class Admin:
        verbose_name = 'Pelanggan'
        verbose_name_plural = 'Pelanggan'  # Menghilangkan pluralisasi default

    def save(self, *args, **kwargs):
        # Save password as plain text without hashing
        super().save(*args, **kwargs)

    def __str__(self):
        return self.namaPelanggan


class Pemesanan(models.Model):
    STATUS_CHOICES = [
        ('Diproses', 'Diproses'),
        ('Dikirim', 'Dikirim'),
        ('Selesai', 'Selesai'),
        ('Dibatalkan', 'Dibatalkan'),
    ]

    idPemesanan = models.AutoField(primary_key=True)
    tanggalPemesanan = models.DateField()
    totalPemesanan = models.IntegerField(default=0)
    keterangan = models.TextField(blank=True, null=True)
    idPelanggan = models.ForeignKey(Pelanggan, on_delete=models.CASCADE)
    status = models.CharField(
        max_length=50, choices=STATUS_CHOICES, default='Diproses')
    buktiBayar = models.ImageField(
        upload_to='bukti_pembayaran/', null=True, blank=True)
    alamatPengiriman = models.TextField(default='Alamat belum diisi')
    notif_feedback = models.BooleanField(default=False)

    class Meta:
        db_table = 'pemesanan'
        verbose_name = 'Pemesanan'
        verbose_name_plural = 'Pemesanan'

    class Admin:
        verbose_name = 'Pemesanan'
        verbose_name_plural = 'Pemesanan'  # Menghilangkan pluralisasi default

    def save(self, *args, **kwargs):
        # If tanggalPemesanan is not set, set it to today's date
        if not self.tanggalPemesanan:
            from django.utils import timezone
            self.tanggalPemesanan = timezone.now().date()

        # Calculate total from detail items if not manually set
        # Calculate the total of all detail items in this order
        try:
            # Only calculate if this is an existing order with detail items
            if self.pk:
                order_details = DetailPemesanan.objects.filter(
                    idKoleksiPemesanan=self)
                calculated_total = sum(
                    detail.subTotal for detail in order_details)
                self.totalPemesanan = calculated_total
        except:
            # If there's an error calculating the total, keep the current value
            pass

        # Removed aggregation logic - will be handled in admin
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Pemesanan {self.idPelanggan}"


class Feedback(models.Model):
    idFeedback = models.AutoField(primary_key=True)
    idPemesanan = models.ForeignKey(
        Pemesanan, on_delete=models.CASCADE, related_name='feedbacks')
    pengirim = models.CharField(max_length=20, choices=[(
        'Pelanggan', 'Pelanggan'), ('Admin', 'Admin')])
    pesan = models.TextField()
    foto = models.ImageField(upload_to='feedback/', null=True, blank=True)
    tanggal = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'feedback'
        verbose_name = 'Feedback'
        verbose_name_plural = 'Feedback'

    def __str__(self):
        return f"Pesan #{self.idPemesanan.idPemesanan} - {self.idPemesanan.idPelanggan.namaPelanggan} ({self.pengirim})"

    def save(self, *args, **kwargs):
        # If this is a new feedback from customer, set notif_feedback to True
        # If this is a new feedback from admin, set notif_feedback to False
        is_new = self.pk is None  # Check if this is a new instance
        super().save(*args, **kwargs)

        if is_new:
            if self.pengirim == 'Pelanggan':
                # Set notification for admin
                self.idPemesanan.notif_feedback = True
                self.idPemesanan.save()
            elif self.pengirim == 'Admin':
                # Clear notification when admin replies
                self.idPemesanan.notif_feedback = False
                self.idPemesanan.save()


class DetailPemesanan(models.Model):
    idDetailPemesanan = models.AutoField(primary_key=True)
    idProduk = models.ForeignKey(Produk, on_delete=models.CASCADE)
    kuantiti = models.IntegerField()
    subTotal = models.IntegerField()
    idKoleksiPemesanan = models.ForeignKey(Pemesanan, on_delete=models.CASCADE)

    class Meta:
        db_table = 'detail_pemesanan'
        verbose_name = 'Detail Pemesanan'
        verbose_name_plural = 'Detail Pemesanan'

    class Admin:
        verbose_name = 'Detail Pemesanan'
        verbose_name_plural = 'Detail Pemesanan'  # Menghilangkan pluralisasi default

    def save(self, *args, **kwargs):
        # Calculate subtotal automatically
        self.subTotal = self.idProduk.harga * self.kuantiti

        # Check if this is an update to an existing record
        is_update = self.pk is not None

        # Get the old quantity if this is an update
        old_kuantiti = 0
        if is_update:
            old_instance = DetailPemesanan.objects.get(pk=self.pk)
            old_kuantiti = old_instance.kuantiti

        super().save(*args, **kwargs)

        # Note: Stock adjustment is now handled in PemesananAdmin based on status changes
        # No stock adjustment here anymore

    def __str__(self):
        return f"Detail Pemesanan {self.idKoleksiPemesanan}"
