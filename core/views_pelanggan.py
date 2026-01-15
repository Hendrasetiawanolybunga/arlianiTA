from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.contrib.auth.hashers import make_password
from django.db.models import Q
from django.db import transaction
from .models import *
from datetime import datetime
import json
from django.contrib.sessions.models import Session
from django.contrib.sessions.backends.db import SessionStore


def get_pelanggan(request):
    """Helper function to get authenticated customer from session"""
    pelanggan_id = request.session.get('pelanggan_id')
    if pelanggan_id:
        try:
            return Pelanggan.objects.get(idPelanggan=pelanggan_id)
        except Pelanggan.DoesNotExist:
            return None
    return None


def pelanggan_required(view_func):
    """Decorator to ensure customer is logged in"""
    def _wrapped_view(request, *args, **kwargs):
        pelanggan = get_pelanggan(request)
        if not pelanggan:
            messages.error(request, "Anda harus login terlebih dahulu.")
            return redirect('pelanggan_login')
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def pelanggan_beranda(request):
    """Customer home page"""
    # Get some products for display (recently added or popular)
    produk_jadi = Produk.objects.order_by('-idProduk')[:6]

    # Get notifications for logged-in customers - orders that have had their payment proof verified
    pelanggan = get_pelanggan(request)
    notifications = []
    if pelanggan:
        # Get orders with payment proof that have been processed (not status 'Diproses')
        notifications = Pemesanan.objects.filter(
            idPelanggan=pelanggan,
            buktiBayar__isnull=False  # Order has payment proof uploaded
        ).exclude(status='Diproses')  # Exclude orders still being processed

    # Count orders with unread feedback notifications for logged-in customers
    pesanan_dengan_notif_feedback = 0
    if pelanggan:
        # Count orders with unread feedback notifications
        pesanan_dengan_notif_feedback = Pemesanan.objects.filter(
            idPelanggan=pelanggan,
            notif_feedback=True
        ).count()

    context = {
        'produk_jadi': produk_jadi,
        'notifications': notifications,
        'pesanan_dengan_notif_feedback': pesanan_dengan_notif_feedback
    }
    return render(request, 'pelanggan/beranda.html', context)


def pelanggan_produk_list(request):
    """List all available products"""
    # Get only available products (stok > 0) - public access
    produk_jadi = Produk.objects.order_by('namaProduk')

    # Count orders with unread feedback notifications for logged-in customers
    pelanggan = get_pelanggan(request)
    pesanan_dengan_notif_feedback = 0
    if pelanggan:
        # Count orders with unread feedback notifications
        pesanan_dengan_notif_feedback = Pemesanan.objects.filter(
            idPelanggan=pelanggan,
            notif_feedback=True
        ).count()

    context = {
        'produk_jadi': produk_jadi,
        'pesanan_dengan_notif_feedback': pesanan_dengan_notif_feedback
    }
    return render(request, 'pelanggan/produk_list.html', context)


def get_cart(request):
    """Helper function to get cart from session"""
    if 'keranjang' not in request.session:
        request.session['keranjang'] = {}
    return request.session['keranjang']


def save_cart(request, cart):
    """Helper function to save cart to session"""
    request.session['keranjang'] = cart
    request.session.modified = True


@pelanggan_required
def pelanggan_keranjang_add(request):
    """Add product to cart"""
    if request.method == 'POST':
        try:
            produk_id = int(request.POST.get('produk_id'))
            kuantiti = int(request.POST.get('kuantiti', 1))

            # Validate product
            try:
                produk = Produk.objects.get(idProduk=produk_id)
            except Produk.DoesNotExist:
                messages.error(request, 'Produk tidak ditemukan.')
                return redirect('pelanggan_keranjang_view')

            # Check stock
            if kuantiti > produk.stok:
                messages.error(
                    request, f'Stok tidak mencukupi. Tersedia: {produk.stok}')
                return redirect('pelanggan_keranjang_view')

            # Get cart
            cart = get_cart(request)

            # Create cart key with product ID
            cart_key = str(produk_id)

            # Add to cart
            if cart_key in cart:
                # Check if adding this quantity would exceed stock
                total_qty = cart[cart_key]['kuantiti'] + kuantiti
                if total_qty > produk.stok:
                    messages.error(
                        request, f'Stok tidak mencukupi. Tersedia: {produk.stok} {produk.satuan}')
                    return redirect('pelanggan_produk_list')
                cart[cart_key]['kuantiti'] += kuantiti
            else:
                # Check if this quantity would exceed stock
                if kuantiti > produk.stok:
                    messages.error(
                        request, f'Stok tidak mencukupi. Tersedia: {produk.stok} {produk.satuan}')
                    return redirect('pelanggan_produk_list')

                cart[cart_key] = {
                    'produk_id': produk_id,
                    'nama': produk.namaProduk,
                    'harga': produk.harga,
                    'kuantiti': kuantiti,
                    'stok': produk.stok,
                    'satuan': produk.satuan,
                    'isi_per_kemasan': produk.isi_per_kemasan
                }

            # Save cart
            save_cart(request, cart)

            messages.success(
                request, f'{produk.namaProduk} berhasil ditambahkan ke keranjang!')
            return redirect('pelanggan_produk_list')
        except Exception as e:
            messages.error(request, f'Error: {str(e)}')
            return redirect('pelanggan_keranjang_view')

    return redirect('pelanggan_keranjang_view')


@pelanggan_required
def pelanggan_keranjang_view(request):
    """View cart items"""
    cart = get_cart(request)
    cart_items = []

    total_keranjang = 0
    updated = False
    
    for cart_key, item_data in list(cart.items()):
        try:
            produk = Produk.objects.get(idProduk=item_data['produk_id'])

            # Calculate total units needed (quantity * isi_per_kemasan)
            total_units_needed = item_data['kuantiti'] * produk.isi_per_kemasan
            
            # Check if requested quantity exceeds available stock
            if total_units_needed > produk.stok:
                # Calculate max allowed quantity based on available stock
                max_kuantiti = produk.stok // produk.isi_per_kemasan
                if max_kuantiti <= 0:
                    # Remove item from cart if no stock available
                    del cart[cart_key]
                    messages.error(request, f"Stok {produk.namaProduk} habis. Item dihapus dari keranjang.")
                    updated = True
                else:
                    # Update quantity in cart
                    cart[cart_key]['kuantiti'] = max_kuantiti
                    # More informative warning message with clearer terminology
                    messages.warning(request, f"Stok {produk.namaProduk} terbatas. Berdasarkan sisa stok {produk.stok} {produk.satuan}, Anda hanya dapat memesan maksimal {max_kuantiti} jumlah.")
                    updated = True

            # Calculate subtotal for this item
            subtotal = item_data['kuantiti'] * item_data['harga']

            # Calculate max allowed quantity based on available stock
            max_kuantiti_display = produk.stok // produk.isi_per_kemasan if produk.isi_per_kemasan > 0 else 0
            
            cart_item = {
                'cart_key': cart_key,
                'produk_obj': produk,
                'nama': item_data['nama'],
                'harga': item_data['harga'],
                'kuantiti': item_data['kuantiti'],
                'stok': produk.stok,  # Update to use actual current stock
                'satuan': item_data['satuan'],
                'isi_per_kemasan': item_data.get('isi_per_kemasan', 1),
                'max_kuantiti_display': max_kuantiti_display,
                'subtotal': subtotal
            }
            cart_items.append(cart_item)
            total_keranjang += subtotal
        except Produk.DoesNotExist:
            # Remove invalid items from cart
            if cart_key in cart:
                del cart[cart_key]
                updated = True

    # Save updated cart if any changes were made
    if updated:
        save_cart(request, cart)
        messages.warning(request, "Jumlah pesanan Anda disesuaikan dengan stok tersedia.")
        # Recalculate cart after updates
        cart = get_cart(request)
        cart_items = []  # Reset and recalculate items
        total_keranjang = 0
        for cart_key, item_data in cart.items():
            try:
                produk = Produk.objects.get(idProduk=item_data['produk_id'])
                subtotal = item_data['kuantiti'] * item_data['harga']
                # Calculate max allowed quantity based on available stock
                max_kuantiti_display = produk.stok // produk.isi_per_kemasan if produk.isi_per_kemasan > 0 else 0
                
                cart_item = {
                    'cart_key': cart_key,
                    'produk_obj': produk,
                    'nama': item_data['nama'],
                    'harga': item_data['harga'],
                    'kuantiti': item_data['kuantiti'],
                    'stok': produk.stok,
                    'satuan': item_data['satuan'],
                    'isi_per_kemasan': item_data.get('isi_per_kemasan', 1),
                    'max_kuantiti_display': max_kuantiti_display,
                    'subtotal': subtotal
                }
                cart_items.append(cart_item)
                total_keranjang += subtotal
            except Produk.DoesNotExist:
                pass

    # Count orders with unread feedback notifications
    pelanggan = get_pelanggan(request)
    pesanan_dengan_notif_feedback = 0
    if pelanggan:
        pesanan_dengan_notif_feedback = Pemesanan.objects.filter(
            idPelanggan=pelanggan,
            notif_feedback=True
        ).count()

    context = {
        'cart_items': cart_items,
        'total_keranjang': total_keranjang,
        'pesanan_dengan_notif_feedback': pesanan_dengan_notif_feedback
    }
    return render(request, 'pelanggan/keranjang.html', context)


@pelanggan_required
def pelanggan_keranjang_update(request):
    """Update cart item quantity"""
    if request.method == 'POST':
        try:
            cart_key = str(request.POST.get('cart_key'))
            kuantiti = int(request.POST.get('kuantiti', 0))

            # Get cart
            cart = get_cart(request)

            # Validate product exists in cart
            if cart_key not in cart:
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'success': False, 'message': 'Item tidak ditemukan di keranjang.'})
                messages.error(request, 'Item tidak ditemukan di keranjang.')
                return redirect('pelanggan_keranjang_view')

            # Get product info from cart
            item = cart[cart_key]
            produk_id = item['produk_id']

            # Validate product
            try:
                produk = Produk.objects.get(idProduk=produk_id)
            except Produk.DoesNotExist:
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'success': False, 'message': 'Produk tidak ditemukan.'})
                messages.error(request, 'Produk tidak ditemukan.')
                return redirect('pelanggan_keranjang_view')

            # Handle removal
            if kuantiti <= 0:
                del cart[cart_key]
                save_cart(request, cart)
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    # Recalculate cart total after removal
                    total_keranjang = 0
                    for item_key, item_data in cart.items():
                        total_keranjang += item_data['kuantiti'] * \
                            item_data['harga']
                    return JsonResponse({'success': True, 'message': 'Item dihapus dari keranjang.', 'new_total': total_keranjang})
                messages.success(request, 'Item dihapus dari keranjang.')
                return redirect('pelanggan_keranjang_view')

            # Check stock
            if kuantiti > produk.stok:
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'success': False, 'message': f'Stok tidak mencukupi. Tersedia: {produk.stok} {produk.satuan}'})
                messages.error(
                    request, f'Stok tidak mencukupi. Tersedia: {produk.stok} {produk.satuan}')
                return redirect('pelanggan_keranjang_view')

            # Update quantity
            cart[cart_key]['kuantiti'] = kuantiti
            save_cart(request, cart)

            # Calculate new subtotal for this item
            new_subtotal = kuantiti * item['harga']

            # Calculate new total for the whole cart
            total_keranjang = 0
            for item_key, item_data in cart.items():
                total_keranjang += item_data['kuantiti'] * item_data['harga']

            # Return JSON response for AJAX request
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': True,
                    'new_subtotal': new_subtotal,
                    'new_total': total_keranjang
                })

            messages.success(request, 'Keranjang diperbarui.')
            return redirect('pelanggan_keranjang_view')
        except ValueError:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'message': 'Invalid quantity value.'})
            messages.error(request, 'Nilai kuantitas tidak valid.')
            return redirect('pelanggan_keranjang_view')
        except Exception as e:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'message': f'Error: {str(e)}'})
            messages.error(request, f'Error: {str(e)}')
            return redirect('pelanggan_keranjang_view')

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'success': False, 'message': 'Invalid request method.'})
    return redirect('pelanggan_keranjang_view')


@pelanggan_required
def pelanggan_keranjang_delete(request):
    """Delete item from cart"""
    if request.method == 'POST':
        try:
            cart_key = str(request.POST.get('cart_key'))

            # Get cart
            cart = get_cart(request)

            # Remove item from cart
            if cart_key in cart:
                del cart[cart_key]
                save_cart(request, cart)

                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    # Recalculate cart total after removal
                    total_keranjang = 0
                    for item_key, item_data in cart.items():
                        total_keranjang += item_data['kuantiti'] * \
                            item_data['harga']
                    return JsonResponse({'success': True, 'message': 'Item dihapus dari keranjang.', 'new_total': total_keranjang})

                messages.success(request, 'Item dihapus dari keranjang.')
            else:
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'success': False, 'message': 'Item tidak ditemukan di keranjang.'})
                messages.error(request, 'Item tidak ditemukan di keranjang.')

        except Exception as e:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'message': f'Error: {str(e)}'})
            messages.error(request, f'Error: {str(e)}')

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'success': False, 'message': 'Invalid request method.'})
    return redirect('pelanggan_keranjang_view')


@pelanggan_required
def pelanggan_checkout_view(request):
    """View checkout page"""
    cart = get_cart(request)

    if not cart:
        messages.error(request, "Keranjang belanja Anda kosong.")
        return redirect('pelanggan_produk_list')

    # Check stock availability and update cart quantities if needed
    updated = False
    for cart_key, item_data in list(cart.items()):  # Use list() to avoid modification during iteration
        try:
            produk = Produk.objects.get(idProduk=item_data['produk_id'])
            # Calculate total units needed (quantity * isi_per_kemasan)
            total_units_needed = item_data['kuantiti'] * produk.isi_per_kemasan
            
            if total_units_needed > produk.stok:
                # Calculate max allowed quantity based on available stock
                max_kuantiti = produk.stok // produk.isi_per_kemasan
                if max_kuantiti <= 0:
                    # Remove item from cart if no stock available
                    del cart[cart_key]
                    messages.error(request, f"Stok {produk.namaProduk} habis. Item dihapus dari keranjang.")
                    updated = True
                else:
                    # Update quantity in cart
                    cart[cart_key]['kuantiti'] = max_kuantiti
                    # More informative warning message with clearer terminology
                    messages.warning(request, f"Stok {produk.namaProduk} terbatas. Berdasarkan sisa stok {produk.stok} {produk.satuan}, Anda hanya dapat memesan maksimal {max_kuantiti} jumlah.")
                    updated = True
        except Produk.DoesNotExist:
            # Remove item from cart if product doesn't exist
            del cart[cart_key]
            updated = True
    
    # Save updated cart if any changes were made
    if updated:
        save_cart(request, cart)
        messages.warning(request, "Jumlah pesanan Anda disesuaikan dengan stok tersedia.")
        # Recalculate cart after updates
        cart = get_cart(request)

    # Calculate total
    total_keranjang = 0
    cart_items = []  # Also prepare cart items for checkout page
    for cart_key, item_data in cart.items():
        try:
            produk = Produk.objects.get(idProduk=item_data['produk_id'])
            # Calculate max allowed quantity based on available stock
            max_kuantiti_display = produk.stok // produk.isi_per_kemasan if produk.isi_per_kemasan > 0 else 0
            
            cart_item = {
                'cart_key': cart_key,
                'produk_obj': produk,
                'nama': item_data['nama'],
                'harga': item_data['harga'],
                'kuantiti': item_data['kuantiti'],
                'stok': produk.stok,
                'satuan': item_data['satuan'],
                'isi_per_kemasan': item_data.get('isi_per_kemasan', 1),
                'max_kuantiti_display': max_kuantiti_display,
                'subtotal': item_data['kuantiti'] * item_data['harga']
            }
            cart_items.append(cart_item)
            total_keranjang += cart_item['subtotal']
        except Produk.DoesNotExist:
            # If product doesn't exist, just add to total without details
            total_keranjang += item_data['kuantiti'] * item_data['harga']

    # Count orders with unread feedback notifications
    pelanggan = get_pelanggan(request)
    pesanan_dengan_notif_feedback = 0
    if pelanggan:
        pesanan_dengan_notif_feedback = Pemesanan.objects.filter(
            idPelanggan=pelanggan,
            notif_feedback=True
        ).count()

    context = {
        'total_keranjang': total_keranjang,
        'cart_items': cart_items,  # Pass cart items to template
        'pesanan_dengan_notif_feedback': pesanan_dengan_notif_feedback
    }
    return render(request, 'pelanggan/checkout.html', context)


@pelanggan_required
def pelanggan_checkout(request):
    """Process checkout"""
    if request.method == 'POST':
        pelanggan = get_pelanggan(request)
        if not pelanggan:
            messages.error(request, "Anda harus login terlebih dahulu.")
            return redirect('pelanggan_login')

        cart = get_cart(request)
        if not cart:
            messages.error(request, "Keranjang belanja Anda kosong.")
            return redirect('pelanggan_produk_list')

        alamat_pengiriman = request.POST.get('alamat_pengiriman', '').strip()
        if not alamat_pengiriman:
            messages.error(request, "Alamat pengiriman harus diisi.")
            return redirect('pelanggan_checkout_view')

        try:
            with transaction.atomic():
                # Validate stock availability before creating order and lock the products
                for cart_key, item_data in cart.items():
                    try:
                        produk = Produk.objects.select_for_update().get(idProduk=item_data['produk_id'])
                        # Calculate total units needed (quantity * isi_per_kemasan)
                        total_units_needed = item_data['kuantiti'] * \
                            produk.isi_per_kemasan
                        if total_units_needed > produk.stok:
                            raise Exception(f"Stok {produk.namaProduk} tidak mencukupi. Tersedia: {produk.stok}, dibutuhkan: {total_units_needed}")
                    except Produk.DoesNotExist:
                        raise Exception("Produk tidak ditemukan.")

                # Calculate total order amount
                total_pesanan = 0
                for cart_key, item_data in cart.items():
                    total_pesanan += item_data['kuantiti'] * item_data['harga']

                # Create order
                pesanan = Pemesanan.objects.create(
                    tanggalPemesanan=datetime.now().date(),
                    totalPemesanan=total_pesanan,
                    idPelanggan=pelanggan,
                    status='Diproses',
                    alamatPengiriman=alamat_pengiriman
                )

                # Add order items and reduce stock
                for cart_key, item_data in cart.items():
                    produk = Produk.objects.select_for_update().get(idProduk=item_data['produk_id'])

                    # Create detail order
                    DetailPemesanan.objects.create(
                        idProduk=produk,
                        kuantiti=item_data['kuantiti'],
                        subTotal=item_data['kuantiti'] * item_data['harga'],
                        idKoleksiPemesanan=pesanan
                    )

                    # Reduce stock based on isi_per_kemasan
                    units_to_reduce = item_data['kuantiti'] * produk.isi_per_kemasan
                    produk.stok -= units_to_reduce
                    produk.save()

                # Upload proof of payment if provided
                if 'bukti_bayar' in request.FILES:
                    pesanan.buktiBayar = request.FILES['bukti_bayar']
                    pesanan.save()

                # Clear cart
                save_cart(request, {})

                messages.success(
                    request, f"Pesanan #{pesanan.idPemesanan} berhasil dibuat. Silakan tunggu konfirmasi selanjutnya.")
                return redirect('pelanggan_pesanan_riwayat')
        except Exception as e:
            messages.error(request, str(e))
            return redirect('pelanggan_checkout_view')

    return redirect('pelanggan_produk_list')


@pelanggan_required
def pelanggan_pesanan_riwayat(request):
    """View order history"""
    pelanggan = get_pelanggan(request)
    if not pelanggan:
        messages.error(request, "Anda harus login terlebih dahulu.")
        return redirect('pelanggan_login')

    # Get all orders for this customer
    pesanan_list = Pemesanan.objects.filter(
        idPelanggan=pelanggan).order_by('-tanggalPemesanan')

    context = {
        'pesanan_list': pesanan_list
    }
    return render(request, 'pelanggan/pesanan_riwayat.html', context)


@pelanggan_required
def pelanggan_pesanan_detail(request, pk):
    """View order detail"""
    pelanggan = get_pelanggan(request)
    if not pelanggan:
        messages.error(request, "Anda harus login terlebih dahulu.")
        return redirect('pelanggan_login')

    try:
        pesanan = Pemesanan.objects.prefetch_related('detailpemesanan_set__idProduk').get(
            idPemesanan=pk,
            idPelanggan=pelanggan
        )

        # Get order items
        order_items = pesanan.detailpemesanan_set.all()

        context = {
            'pesanan': pesanan,
            'order_items': order_items
        }
        return render(request, 'pelanggan/pesanan_detail.html', context)

    except Pemesanan.DoesNotExist:
        messages.error(request, "Pesanan tidak ditemukan.")
        return redirect('pelanggan_pesanan_riwayat')


@pelanggan_required
def pelanggan_pesanan_feedback(request, pk):
    """Handle feedback for a specific order"""
    pelanggan = get_pelanggan(request)
    if not pelanggan:
        messages.error(request, "Pelanggan tidak ditemukan.")
        return redirect('pelanggan_login')

    try:
        pesanan = Pemesanan.objects.prefetch_related('feedbacks').get(
            idPemesanan=pk,
            idPelanggan=pelanggan
        )

        # Only allow feedback for 'Dikirim' or 'Selesai' orders
        if pesanan.status not in ['Dikirim', 'Selesai']:
            messages.error(
                request, "Feedback hanya bisa dilakukan untuk pesanan yang sudah dikirim atau selesai.")
            return redirect('pelanggan_pesanan_riwayat')

        if request.method == 'POST':
            pesan = request.POST.get('pesan', '').strip()
            foto = request.FILES.get('foto')

            if pesan and foto:  # Require both message and photo
                feedback = Feedback.objects.create(
                    idPemesanan=pesanan,
                    pengirim='Pelanggan',
                    pesan=pesan,
                    foto=foto
                )

                # Set notification flag for admin
                pesanan.notif_feedback = True
                pesanan.save()

                messages.success(request, "Feedback berhasil dikirim.")
                return redirect('pelanggan_pesanan_feedback', pk=pk)
            elif not foto:
                messages.error(request, "Foto feedback wajib diunggah.")
            else:
                messages.error(request, "Pesan feedback tidak boleh kosong.")

        # Get all feedback for this order
        feedbacks = pesanan.feedbacks.all().order_by('tanggal')

        context = {
            'pesanan': pesanan,
            'feedbacks': feedbacks
        }
        return render(request, 'pelanggan/feedback.html', context)

    except Pemesanan.DoesNotExist:
        messages.error(request, "Pesanan tidak ditemukan.")
        return redirect('pelanggan_pesanan_riwayat')


def pelanggan_login(request):
    """Customer login"""
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        try:
            pelanggan = Pelanggan.objects.get(username=username)
            # Since passwords are stored as plain text, just compare directly
            if pelanggan.password == password:
                # Store customer info in session
                request.session['pelanggan_id'] = pelanggan.idPelanggan
                request.session['pelanggan_nama'] = pelanggan.namaPelanggan
                messages.success(
                    request, f"Selamat datang, {pelanggan.namaPelanggan}!")
                return redirect('pelanggan_beranda')
            else:
                messages.error(request, "Password salah.")
        except Pelanggan.DoesNotExist:
            messages.error(request, "Username tidak ditemukan.")

    return render(request, 'pelanggan/login.html')


def pelanggan_register(request):
    """Customer registration"""
    if request.method == 'POST':
        nama = request.POST.get('nama')
        alamat = request.POST.get('alamat')
        no_telp = request.POST.get('no_telp')
        username = request.POST.get('username')
        password = request.POST.get('password')
        confirm_password = request.POST.get('confirm_password')

        # Validation
        if password != confirm_password:
            messages.error(
                request, "Password dan konfirmasi password tidak cocok.")
            return render(request, 'pelanggan/register.html')

        if len(password) < 6:
            messages.error(request, "Password minimal 6 karakter.")
            return render(request, 'pelanggan/register.html')

        # Check if username already exists
        if Pelanggan.objects.filter(username=username).exists():
            messages.error(request, "Username sudah digunakan.")
            return render(request, 'pelanggan/register.html')

        # Create customer
        try:
            pelanggan = Pelanggan.objects.create(
                namaPelanggan=nama,
                alamat=alamat,
                noTelp=no_telp,
                username=username,
                password=password  # Password is stored as plain text
            )
            messages.success(request, "Registrasi berhasil. Silakan login.")
            return redirect('pelanggan_login')
        except Exception as e:
            messages.error(request, f"Error saat registrasi: {str(e)}")

    return render(request, 'pelanggan/register.html')


@pelanggan_required
def pelanggan_pesanan_batalkan(request, pesanan_id):
    """Cancel an order"""
    pelanggan = get_pelanggan(request)
    if not pelanggan:
        messages.error(request, "Anda harus login terlebih dahulu.")
        return redirect('pelanggan_login')

    try:
        pesanan = Pemesanan.objects.get(
            idPemesanan=pesanan_id,
            idPelanggan=pelanggan,
            status='Diproses'  # Only allow cancellation for orders in 'Diproses' status
        )

        # Update order status to 'Dibatalkan'
        pesanan.status = 'Dibatalkan'
        pesanan.save()

        # Restore stock for canceled order
        order_items = DetailPemesanan.objects.filter(
            idKoleksiPemesanan=pesanan)
        for item in order_items:
            produk = item.idProduk
            # Calculate units to restore based on isi_per_kemasan
            units_to_restore = item.kuantiti * produk.isi_per_kemasan
            produk.stok += units_to_restore
            produk.save()

        messages.success(
            request, f"Pesanan #{pesanan.idPemesanan} berhasil dibatalkan.")

    except Pemesanan.DoesNotExist:
        messages.error(
            request, "Pesanan tidak ditemukan atau tidak dapat dibatalkan.")

    return redirect('pelanggan_pesanan_riwayat')


def pelanggan_logout(request):
    """Customer logout"""
    # Clear customer session
    if 'pelanggan_id' in request.session:
        del request.session['pelanggan_id']
    if 'pelanggan_nama' in request.session:
        del request.session['pelanggan_nama']

    messages.success(request, "Anda telah logout.")
    return redirect('pelanggan_beranda')


@pelanggan_required
def pelanggan_akun(request):
    """Customer account page"""
    pelanggan = get_pelanggan(request)
    if not pelanggan:
        messages.error(request, "Anda harus login terlebih dahulu.")
        return redirect('pelanggan_login')

    # Count orders with unread feedback notifications
    pesanan_dengan_notif_feedback = Pemesanan.objects.filter(
        idPelanggan=pelanggan,
        notif_feedback=True
    ).count()

    context = {
        'pelanggan': pelanggan,
        'pesanan_dengan_notif_feedback': pesanan_dengan_notif_feedback
    }
    return render(request, 'pelanggan/akun.html', context)
