from django.shortcuts import render, redirect
from django.contrib.admin.views.decorators import staff_member_required
from django.utils import timezone
from datetime import timedelta
from django.db.models import Sum
from django.contrib import messages
from django.db import transaction
from django.core.exceptions import ValidationError
from .models import Produk, Pelanggan, Pemesanan, Produksi, DetailProduksi, Karyawan, BahanBaku
from .admin import admin_dashboard_context


@staff_member_required
def admin_dashboard(request):
    # Get dashboard context data
    context = admin_dashboard_context()

    # Add monthly revenue data for the chart
    from django.db.models import Sum
    from django.utils import timezone
    from datetime import datetime, timedelta
    import json

    # Get current year and calculate monthly revenue
    current_year = timezone.now().year
    labels = []
    monthly_revenue = []

    for month in range(1, 13):
        # Get revenue for each month
        revenue = Pemesanan.objects.filter(
            tanggalPemesanan__year=current_year,
            tanggalPemesanan__month=month,
            status__in=['Dikirim', 'Selesai']
        ).aggregate(total=Sum('totalPemesanan'))['total'] or 0

        # Month names like 'Jan', 'Feb', etc.
        labels.append(datetime(current_year, month, 1).strftime('%b'))
        monthly_revenue.append(revenue)

    # Add chart data to context as JSON strings
    context['labels'] = json.dumps(labels)
    context['monthly_revenue'] = json.dumps(monthly_revenue)

    return render(request, 'admin/index.html', context)


def karyawan_login(request):
    if request.session.get('karyawan_id'):
        return redirect('core:karyawan_dashboard')

    if request.method == 'POST':
        username = request.POST.get('username')
        # Password yang dimasukkan pengguna (plain text)
        password = request.POST.get('password')

        try:
            karyawan = Karyawan.objects.get(username=username)
        except Karyawan.DoesNotExist:
            karyawan = None

        # Compare password as plain text
        if karyawan and password == karyawan.password:
            # Login Berhasil: Set session
            request.session['karyawan_id'] = karyawan.idKaryawan
            request.session['karyawan_nama'] = karyawan.nama
            messages.success(request, f"Selamat datang, {karyawan.nama}!")
            return redirect('core:karyawan_dashboard')
        else:
            messages.error(request, "Username atau Password salah.")

    return render(request, 'karyawan/karyawan_login.html')


def karyawan_logout(request):
    # Remove karyawan_id from session
    if 'karyawan_id' in request.session:
        del request.session['karyawan_id']
    if 'karyawan_nama' in request.session:
        del request.session['karyawan_nama']
    messages.info(request, "Anda telah logout.")
    return redirect('core:karyawan_login')


def karyawan_dashboard(request):
    # Check if karyawan is logged in
    if not request.session.get('karyawan_id'):
        messages.warning(request, "Anda harus login terlebih dahulu.")
        return redirect('core:karyawan_login')

    karyawan_id = request.session.get('karyawan_id')

    # Get karyawan object
    try:
        karyawan = Karyawan.objects.get(idKaryawan=karyawan_id)
    except Karyawan.DoesNotExist:
        messages.error(request, "Data karyawan tidak ditemukan.")
        return redirect('core:karyawan_login')

    # Get bahan baku for the modal with additional unit information
    bahan_baku = BahanBaku.objects.order_by('nama')

    # Get recent productions by this karyawan
    recent_productions = Produksi.objects.filter(
        idKaryawan=karyawan).order_by('-tanggalProduksi')[:10]

    # Calculate production statistics
    total_productions = Produksi.objects.filter(idKaryawan=karyawan).count()
    total_tahu = Produksi.objects.filter(
        idKaryawan=karyawan, jenisHasil='Tahu').count()
    total_tempe = Produksi.objects.filter(
        idKaryawan=karyawan, jenisHasil='Tempe').count()

    context = {
        'karyawan': karyawan,
        'bahan_baku': bahan_baku,
        'recent_productions': recent_productions,
        'total_productions': total_productions,
        'total_tahu': total_tahu,
        'total_tempe': total_tempe,
    }

    return render(request, 'karyawan/karyawan_dashboard.html', context)


def karyawan_produksi_input(request):
    if not request.session.get('karyawan_id'):
        messages.warning(request, "Anda harus login.")
        return redirect('core:karyawan_login')

    karyawan_id = request.session.get('karyawan_id')

    if request.method == 'POST':
        # --- Data Produksi Utama ---
        tanggalProduksi = request.POST.get('tanggalProduksi')
        jenisHasil = request.POST.get('jenisHasil')
        jumlahHasil = request.POST.get('jumlahHasil')
        satuanHasil = request.POST.get('satuanHasil')
        keterangan = request.POST.get('keterangan')

        # --- Data Detail Produksi (Bahan Baku) ---
        bahan_baku_ids = request.POST.getlist('idBahanBaku[]')
        jumlah_terpakai = request.POST.getlist('jumlahBahanTerpakai[]')

        try:
            with transaction.atomic():
                # 1. Simpan Data Produksi Utama
                new_produksi = Produksi(
                    tanggalProduksi=tanggalProduksi,
                    jenisHasil=jenisHasil,
                    jumlahHasil=jumlahHasil,
                    satuanHasil=satuanHasil,
                    keterangan=keterangan,
                    idKaryawan_id=karyawan_id
                )
                new_produksi.save()

                # 2. Simpan Detail Produksi (Menggunakan clean/save logic di Model)
                for bahan_id, jml_terpakai in zip(bahan_baku_ids, jumlah_terpakai):
                    if jml_terpakai and float(jml_terpakai) > 0:
                        DetailProduksi.objects.create(
                            idProduksi=new_produksi,
                            idBahanBaku_id=bahan_id,
                            jumlahBahanTerpakai=float(jml_terpakai)
                            # Removed satuan since it's handled by the model now
                        )

            messages.success(
                request, f"Produksi {jenisHasil} berhasil dicatat!")
            return redirect('core:karyawan_dashboard')

        except ValidationError as e:
            messages.error(request, f"Error validasi: {', '.join(e.messages)}")
            return redirect('core:karyawan_dashboard')
        except Exception as e:
            messages.error(request, f"Gagal mencatat produksi: {str(e)}")
            return redirect('core:karyawan_dashboard')

        pass
