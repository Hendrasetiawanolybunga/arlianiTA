from .models import Produk
from django.db import models


def stock_alerts(request):
    """
    Context processor untuk menampilkan alert stok kritis di semua halaman admin
    """
    from .models import BahanBaku
    from django.db.models import F

    # Get products with critical stock levels
    produk_menipis = Produk.objects.filter(stok__lte=F('stok_minimum'))

    # Get raw materials with critical stock levels
    bahan_menipis = BahanBaku.objects.filter(stok__lte=F('stok_minimum'))

    # Combine both lists for display
    stok_kritis = {
        'produk': produk_menipis,
        'bahan_baku': bahan_menipis,
    }

    # Calculate total count
    jumlah_kritis = produk_menipis.count() + bahan_menipis.count()

    # Print debug info to terminal
    print(
        f"DEBUG STOK: Produk Menipis: {produk_menipis.count()}, Bahan Baku Menipis: {bahan_menipis.count()}, Total: {jumlah_kritis}")

    return {
        'stok_kritis': stok_kritis,
        'jumlah_kritis': jumlah_kritis
    }
