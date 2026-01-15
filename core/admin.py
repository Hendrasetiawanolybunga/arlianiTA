from django.contrib.admin import AdminSite
from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django import forms
from .models import *
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch
from datetime import datetime
from django.db.models import Sum, F
from django.contrib import messages
import io
import os

# Register your models here.


class BahanBakuAdmin(admin.ModelAdmin):
    list_display = ['nama', 'stok', 'stok_minimum', 'satuan', 'harga']
    search_fields = ['nama']
    list_filter = ['satuan']
    ordering = ['nama']


class ProdukAdmin(admin.ModelAdmin):
    list_display = ['namaProduk', 'harga', 'stok',
                    'stok_minimum', 'isi_per_kemasan', 'satuan']
    search_fields = ['namaProduk']
    list_filter = ['satuan', 'harga']
    ordering = ['namaProduk']
    readonly_fields = ['stok_display']

    def stok_display(self, obj):
        return obj.stok_display
    stok_display.short_description = 'Stok Tampilan'


class FeedbackInline(admin.TabularInline):
    model = Feedback
    extra = 1  # Provide a blank row for admin to type a reply
    readonly_fields = ('tanggal',)
    can_delete = False
    # Exclude idPemesanan from inline
    fields = ('pengirim', 'pesan', 'foto', 'tanggal')

    def save_model(self, request, obj, form, change):
        # Automatically set pengirim to 'Admin' when admin creates feedback
        if not change:  # New instance
            obj.pengirim = 'Admin'
        super().save_model(request, obj, form, change)


class DetailPemesananInline(admin.TabularInline):
    model = DetailPemesanan
    extra = 1
    fields = ('idProduk', 'kuantiti', 'subTotal')
    readonly_fields = ('subTotal',)
    can_delete = True
    show_change_link = True


class DetailProduksiInline(admin.TabularInline):
    model = DetailProduksi
    extra = 1
    # Changed from idProduk to idBahanBaku
    fields = ('idBahanBaku', 'jumlahBahanTerpakai')
    can_delete = True
    show_change_link = True


class PemesananAdmin(admin.ModelAdmin):
    list_display = ['idPemesanan', 'idPelanggan', 'tanggalPemesanan',
                    'totalPemesanan', 'status', 'buktiBayar']
    list_filter = ['status', 'tanggalPemesanan', 'idPelanggan']
    search_fields = ['idPemesanan', 'idPelanggan__namaPelanggan']
    readonly_fields = ['idPemesanan', 'tanggalPemesanan',
                       'totalPemesanan', 'buktiBayar']
    # Remove FeedbackInline as requested - feedback has its own menu
    inlines = [DetailPemesananInline]  # Only include DetailPemesananInline
    actions = ['export_selected_to_pdf', 'mark_as_sent',
               'mark_as_completed', 'mark_as_cancelled']

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_related('idPelanggan').prefetch_related('detailpemesanan_set__idProduk')

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        # Make idPelanggan read-only when editing existing object
        if obj:
            form.base_fields['idPelanggan'].widget.attrs['readonly'] = True
        return form

    def change_view(self, request, object_id, form_url='', extra_context=None):
        extra_context = extra_context or {}
        # Add the order object to the context so we can access it in the template
        order = self.get_object(request, object_id)
        if order:
            extra_context['order'] = order
        return super().change_view(request, object_id, form_url, extra_context)

    def response_change(self, request, obj):
        # Handle custom actions from the change form
        if "_update_stock" in request.POST:
            # Process stock update logic
            detail_items = obj.detailpemesanan_set.all()
            for detail in detail_items:
                produk = detail.idProduk
                # Calculate how many units to reduce based on isi_per_kemasan
                units_to_reduce = detail.kuantiti * produk.isi_per_kemasan
                if produk.stok >= units_to_reduce:
                    produk.stok -= units_to_reduce
                    produk.save()
                    self.message_user(
                        request, f"Stok {produk.namaProduk} berkurang {units_to_reduce} unit", messages.SUCCESS)
                else:
                    self.message_user(
                        request, f"Stok {produk.namaProduk} tidak mencukupi untuk pengurangan {units_to_reduce} unit", messages.ERROR)
            return HttpResponseRedirect(request.get_full_path())
        return super().response_change(request, obj)

    def notif_feedback_badge(self, obj):
        """Display notification badge for unread feedback"""
        if obj.notif_feedback:
            return format_html(
                '<span class="badge" style="background-color: #dc3545; color: white;">!</span>'
            )
        return ""
    notif_feedback_badge.short_description = 'Feedback'

    def mark_as_sent(self, request, queryset):
        updated_count = queryset.update(status='Dikirim')
        self.message_user(
            request,
            f"{updated_count} pesanan berhasil ditandai sebagai Dikirim.",
            messages.SUCCESS
        )
    mark_as_sent.short_description = "Tandai pesanan terpilih sebagai Dikirim"

    def mark_as_completed(self, request, queryset):
        updated_count = queryset.update(status='Selesai')
        self.message_user(
            request,
            f"{updated_count} pesanan berhasil ditandai sebagai Selesai.",
            messages.SUCCESS
        )
    mark_as_completed.short_description = "Tandai pesanan terpilih sebagai Selesai"

    def mark_as_cancelled(self, request, queryset):
        updated_count = queryset.update(status='Dibatalkan')
        self.message_user(
            request,
            f"{updated_count} pesanan berhasil ditandai sebagai Dibatalkan.",
            messages.SUCCESS
        )
    mark_as_cancelled.short_description = "Tandai pesanan terpilih sebagai Dibatalkan"

    def export_selected_to_pdf(self, request, queryset):
        # Create a PDF document in memory
        buffer = io.BytesIO()

        # Create the PDF object, using the buffer as its "file."
        doc = SimpleDocTemplate(buffer, pagesize=A4,
                                topMargin=0.5*inch, bottomMargin=0.5*inch,
                                leftMargin=0.75*inch, rightMargin=0.75*inch)

        # Container for the 'Flowable' objects
        elements = []

        # Get sample stylesheet
        styles = getSampleStyleSheet()
        styleN = styles['Normal']
        styleH = styles['Heading1']

        # Custom styles
        header_style = ParagraphStyle(
            'CustomHeader',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=12,
            alignment=1,  # Center alignment
        )

        # Add title
        title = Paragraph('Laporan Penjualan', header_style)
        elements.append(title)
        elements.append(Spacer(1, 12))

        # Create table data
        data = [['ID', 'Tanggal', 'Pelanggan', 'Total', 'Status']]

        for pemesanan in queryset:
            data.append([
                str(pemesanan.idPemesanan),
                pemesanan.tanggalPemesanan.strftime('%d/%m/%Y'),
                pemesanan.idPelanggan.namaPelanggan,
                f"Rp {pemesanan.totalPemesanan:,}",
                pemesanan.status
            ])

        # Create table
        table = Table(data)

        # Add style to table
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))

        # Add table to elements
        elements.append(table)

        # Build PDF
        doc.build(elements)

        # Get the value of the BytesIO buffer and write it to response
        pdf = buffer.getvalue()
        buffer.close()

        # Create HTTP response
        from django.http import HttpResponse
        response = HttpResponse(pdf, content_type='application/pdf')
        response['Content-Disposition'] = 'attachment; filename="laporan_penjualan.pdf"'
        return response

    export_selected_to_pdf.short_description = "Ekspor pesanan terpilih ke PDF"


class FeedbackAdmin(admin.ModelAdmin):
    list_display = ['idFeedback', 'get_pemesanan_info',
                    'pengirim', 'pesan', 'tanggal', 'aksi_balas']
    list_filter = ['pengirim', 'tanggal', 'idPemesanan__idPelanggan']
    search_fields = ['pesan', 'idPemesanan__idPemesanan',
                     'idPemesanan__idPelanggan__namaPelanggan']
    readonly_fields = ['tanggal']
    # Exclude from the main form since we're using a custom method
    exclude = ('idPemesanan',)

    def get_pemesanan_info(self, obj):
        """Display user-friendly 'Pemesanan oleh [Nama Pelanggan]' format"""
        return f"Pesanan #{obj.idPemesanan.idPemesanan} oleh {obj.idPemesanan.idPelanggan.namaPelanggan}"
    get_pemesanan_info.short_description = 'Info Pesanan'
    get_pemesanan_info.admin_order_field = 'idPemesanan__idPelanggan__namaPelanggan'

    def aksi_balas(self, obj):
        """Create a chat icon link that opens the reply form with the order ID pre-filled"""
        url = reverse(
            'admin:core_feedback_add')  # Adjust the URL name as needed
        return format_html(
            '<a href="{}?idPemesanan={}" class="btn btn-sm btn-outline-primary" target="_blank"> balas</a>',
            url, obj.idPemesanan.idPemesanan
        )
    aksi_balas.short_description = 'Aksi'

    def get_changeform_initial_data(self, request):
        """Auto-populate idPemesanan and pengirim fields when replying"""
        initial = super().get_changeform_initial_data(request)
        if 'idPemesanan' in request.GET:
            initial['idPemesanan'] = request.GET['idPemesanan']
            initial['pengirim'] = 'Admin'
        return initial

    def get_readonly_fields(self, request, obj=None):
        """Make idPemesanan and pengirim fields ReadOnly when auto-filled"""
        readonly_fields = self.readonly_fields
        if 'idPemesanan' in request.GET:
            readonly_fields = tuple(readonly_fields) + \
                ('idPemesanan', 'pengirim')
        return readonly_fields

    def save_model(self, request, obj, form, change):
        # If idPemesanan is in GET parameters, set it before saving
        if 'idPemesanan' in request.GET:
            id_pemesanan = request.GET.get('idPemesanan')
            obj.idPemesanan_id = id_pemesanan
            obj.pengirim = 'Admin'  # Set pengirim to Admin for admin replies
        super().save_model(request, obj, form, change)


class DetailPemesananInline(admin.TabularInline):
    model = DetailPemesanan
    extra = 1
    fields = ('idProduk', 'kuantiti', 'subTotal')
    readonly_fields = ('subTotal',)
    can_delete = True
    show_change_link = True


class ProduksiAdmin(admin.ModelAdmin):
    list_display = ['idProduksi', 'tanggalProduksi',
                    'jenisHasil', 'jumlahHasil', 'satuanHasil', 'idKaryawan']
    list_filter = ['tanggalProduksi', 'jenisHasil', 'idKaryawan']
    search_fields = ['jenisHasil', 'idKaryawan__nama']
    date_hierarchy = 'tanggalProduksi'
    inlines = [DetailProduksiInline]

    def response_add(self, request, obj, post_url_continue=None):
        # After adding a new production entry, redirect to the same page to allow for another entry
        if "_continue" in request.POST:
            return super().response_add(request, obj, post_url_continue)
        else:
            # Redirect to the same page to allow adding another entry
            return HttpResponseRedirect(request.path)


class DetailProduksiInline(admin.TabularInline):
    model = DetailProduksi
    extra = 1
    # Changed from idProduk to idBahanBaku
    fields = ('idBahanBaku', 'jumlahBahanTerpakai')
    can_delete = True
    show_change_link = True


def admin_dashboard_context():
    """Function to provide dashboard context data"""
    total_pelanggan = Pelanggan.objects.count()
    total_produk = Produk.objects.count()
    total_bahan_baku = BahanBaku.objects.count()
    total_pemesanan = Pemesanan.objects.count()
    total_pemesanan_diproses = Pemesanan.objects.filter(
        status='Diproses').count()

    # Calculate total revenue
    total_pendapatan = Pemesanan.objects.filter(status__in=['Dikirim', 'Selesai']).aggregate(
        total=Sum('totalPemesanan')
    )['total'] or 0

    # Get recent orders
    recent_orders = Pemesanan.objects.select_related(
        'idPelanggan').order_by('-tanggalPemesanan')[:5]

    # Get products with critical stock levels (stok <= stok_minimum)
    produk_menipis = Produk.objects.filter(
        stok__lte=F('stok_minimum')).order_by('stok')

    # Get raw materials with critical stock levels (stok <= stok_minimum)
    bahan_menipis = BahanBaku.objects.filter(
        stok__lte=F('stok_minimum')).order_by('stok')

    # Combine both lists for display
    stok_kritis = {
        'produk': produk_menipis,
        'bahan_baku': bahan_menipis,
    }
    jumlah_kritis = produk_menipis.count() + bahan_menipis.count()

    context = {
        'total_pelanggan': total_pelanggan,
        'total_produk': total_produk,
        'total_bahan_baku': total_bahan_baku,
        'total_pemesanan': total_pemesanan,
        'total_pemesanan_diproses': total_pemesanan_diproses,
        'total_pendapatan': total_pendapatan,
        'recent_orders': recent_orders,
        'stok_kritis': stok_kritis,
        'jumlah_kritis': jumlah_kritis,
    }
    return context


def report_filter_penjualan(request):
    """View for penjualan report filter"""
    from django.db.models import Q
    from datetime import datetime

    # Define status choices for the template
    status_choices = Pemesanan.STATUS_CHOICES

    # Initialize with all orders
    filtered_data = Pemesanan.objects.select_related('idPelanggan').all()
    submitted_filters = {}

    if request.method == 'POST':
        date_from = request.POST.get('date_from')
        date_to = request.POST.get('date_to')
        status = request.POST.get('status')

        # Store submitted filters for template
        submitted_filters = {
            'date_from': date_from,
            'date_to': date_to,
            'status': status
        }

        # Apply filters
        if date_from:
            try:
                date_from = datetime.strptime(date_from, '%Y-%m-%d').date()
                filtered_data = filtered_data.filter(
                    tanggalPemesanan__gte=date_from)
            except ValueError:
                pass

        if date_to:
            try:
                date_to = datetime.strptime(date_to, '%Y-%m-%d').date()
                filtered_data = filtered_data.filter(
                    tanggalPemesanan__lte=date_to)
            except ValueError:
                pass

        if status:
            filtered_data = filtered_data.filter(status=status)

    context = {
        'status_choices': status_choices,
        'filtered_data': filtered_data,
        'submitted_filters': submitted_filters
    }
    return render(request, 'admin/report_filter_penjualan.html', context)


def report_filter_produk(request):
    """View for produk report filter"""
    from datetime import datetime

    # Initialize with all products
    filtered_data = Produk.objects.all()
    submitted_filters = {}

    if request.method == 'POST':
        # For produk report, we might want to filter by name or other criteria
        nama_produk = request.POST.get('nama_produk')
        harga_min = request.POST.get('harga_min')
        harga_max = request.POST.get('harga_max')

        # Store submitted filters for template
        submitted_filters = {
            'nama_produk': nama_produk,
            'harga_min': harga_min,
            'harga_max': harga_max
        }

        # Apply filters
        if nama_produk:
            filtered_data = filtered_data.filter(
                namaProduk__icontains=nama_produk)

        if harga_min:
            try:
                harga_min = int(harga_min)
                filtered_data = filtered_data.filter(harga__gte=harga_min)
            except ValueError:
                pass

        if harga_max:
            try:
                harga_max = int(harga_max)
                filtered_data = filtered_data.filter(harga__lte=harga_max)
            except ValueError:
                pass

    context = {
        'filtered_data': filtered_data,
        'submitted_filters': submitted_filters
    }
    return render(request, 'admin/report_filter_produk.html', context)


def report_filter_produksi(request):
    """View for produksi report filter"""
    from datetime import datetime

    # Initialize with all productions
    filtered_data = Produksi.objects.select_related('idKaryawan').all()
    submitted_filters = {}

    if request.method == 'POST':
        date_from = request.POST.get('date_from')
        date_to = request.POST.get('date_to')
        jenis_hasil = request.POST.get('jenis_hasil')

        # Store submitted filters for template
        submitted_filters = {
            'date_from': date_from,
            'date_to': date_to,
            'jenis_hasil': jenis_hasil
        }

        # Apply filters
        if date_from:
            try:
                date_from = datetime.strptime(date_from, '%Y-%m-%d').date()
                filtered_data = filtered_data.filter(
                    tanggalProduksi__gte=date_from)
            except ValueError:
                pass

        if date_to:
            try:
                date_to = datetime.strptime(date_to, '%Y-%m-%d').date()
                filtered_data = filtered_data.filter(
                    tanggalProduksi__lte=date_to)
            except ValueError:
                pass

        if jenis_hasil:
            filtered_data = filtered_data.filter(jenisHasil=jenis_hasil)

    context = {
        'filtered_data': filtered_data,
        'submitted_filters': submitted_filters
    }
    return render(request, 'admin/report_filter_produksi.html', context)


def report_penjualan_pdf(request):
    # Create a PDF document in memory
    buffer = io.BytesIO()

    # Create the PDF object, using the buffer as its "file."
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            topMargin=0.5*inch, bottomMargin=0.5*inch,
                            leftMargin=0.75*inch, rightMargin=0.75*inch)

    # Container for the 'Flowable' objects
    elements = []

    # Get sample stylesheet
    styles = getSampleStyleSheet()
    styleN = styles['Normal']
    styleH = styles['Heading1']

    # Custom styles for Kop Surat
    header_style = ParagraphStyle(
        'CustomHeader',
        parent=styles['Heading1'],
        fontSize=14,
        spaceAfter=6,
        alignment=1,  # Center alignment
    )

    subheader_style = ParagraphStyle(
        'CustomSubHeader',
        parent=styles['Normal'],
        fontSize=11,  # Slightly smaller font
        spaceAfter=6,
        alignment=1,
    )

    # Add Kop Surat
    elements.append(Paragraph('Mayckel Product', header_style))
    elements.append(
        Paragraph('Jl. Jurusan Oekabiti kode pos 85362', subheader_style))
    elements.append(Paragraph('Telp: +62 812-3456-7890', subheader_style))

    # Add thick horizontal line that spans full width
    elements.append(Spacer(1, 12))
    from reportlab.graphics.shapes import Drawing, Line
    d = Drawing(500, 1)  # Increase width to span full page
    line = Line(0, 0, 500, 0)  # Full width line
    line.strokeColor = colors.black
    line.strokeWidth = 2  # Thick line
    d.add(line)
    elements.append(d)

    # Add space after line
    elements.append(Spacer(1, 12))

    # Add report title
    title = Paragraph('Laporan Penjualan', header_style)
    elements.append(title)
    elements.append(Spacer(1, 12))

    # Import datetime at the beginning of the function
    from datetime import datetime

    # Get data with filtering support
    pemesanan_list = Pemesanan.objects.select_related('idPelanggan').all()

    # Apply filters if provided in GET parameters
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    status = request.GET.get('status')

    if date_from and date_from.strip():  # Check if not empty string
        try:
            date_from_parsed = datetime.strptime(date_from, '%Y-%m-%d').date()
            pemesanan_list = pemesanan_list.filter(
                tanggalPemesanan__gte=date_from_parsed)
        except ValueError:
            pass

    if date_to and date_to.strip():  # Check if not empty string
        try:
            date_to_parsed = datetime.strptime(date_to, '%Y-%m-%d').date()
            pemesanan_list = pemesanan_list.filter(
                tanggalPemesanan__lte=date_to_parsed)
        except ValueError:
            pass

    if status:
        pemesanan_list = pemesanan_list.filter(status=status)

    # Create table data with auto-numbering
    data = [['No', 'Tanggal', 'Pelanggan', 'Total', 'Status']]

    for idx, pemesanan in enumerate(pemesanan_list, 1):
        data.append([
            str(idx),
            pemesanan.tanggalPemesanan.strftime('%d/%m/%Y'),
            pemesanan.idPelanggan.namaPelanggan,
            f"Rp {pemesanan.totalPemesanan:,}",
            pemesanan.status
        ])

    # Create table with full width - adjust column widths to span full page
    # Adjusted to fill page
    table = Table(data, colWidths=[40, 80, 120, 120, 80])

    # Add style to table
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('ALIGN', (0, 0), (0, -1), 'CENTER'),  # Center align the 'No' column
    ]))

    # Add table to elements
    elements.append(table)

    # Signature section using 2-column table
    # Column 1 (330pt) empty, Column 2 (150pt) contains signature
    sig_data = [
        ['', f'Oesao, {datetime.now().strftime("%d %B %Y")}'],
        ['', ''],  # Empty row for signature space
        ['', ''],  # Additional empty row
        ['', '(Tius Punuf)']
    ]
    sig_table = Table(sig_data, colWidths=[330, 150])
    sig_table.setStyle(TableStyle([
        ('ALIGN', (1, 0), (1, -1), 'CENTER'),
        ('FONTNAME', (1, 0), (1, 0), 'Helvetica'),
        ('FONTNAME', (1, 3), (1, 3), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (1, 1), (1, 1), 30),  # Space for signature
    ]))
    elements.append(Spacer(1, 24))
    elements.append(sig_table)

    # Build PDF
    doc.build(elements)

    # Get the value of the BytesIO buffer and write it to response
    pdf = buffer.getvalue()
    buffer.close()

    # Create HTTP response
    from django.http import HttpResponse
    response = HttpResponse(pdf, content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="report_penjualan.pdf"'
    return response


def report_produk_pdf(request):
    # Create a PDF document in memory
    buffer = io.BytesIO()

    # Create the PDF object, using the buffer as its "file."
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            topMargin=0.5*inch, bottomMargin=0.5*inch,
                            leftMargin=0.75*inch, rightMargin=0.75*inch)

    # Container for the 'Flowable' objects
    elements = []

    # Get sample stylesheet
    styles = getSampleStyleSheet()
    styleN = styles['Normal']
    styleH = styles['Heading1']

    # Custom styles for Kop Surat
    header_style = ParagraphStyle(
        'CustomHeader',
        parent=styles['Heading1'],
        fontSize=14,
        spaceAfter=6,
        alignment=1,  # Center alignment
    )

    subheader_style = ParagraphStyle(
        'CustomSubHeader',
        parent=styles['Normal'],
        fontSize=11,  # Slightly smaller font
        spaceAfter=6,
        alignment=1,
    )

    # Add Kop Surat
    elements.append(Paragraph('Mayckel Product', header_style))
    elements.append(
        Paragraph('Jl. Jurusan Oekabiti kode pos 85362', subheader_style))
    elements.append(Paragraph('Telp: +62 812-3456-7890', subheader_style))

    # Add thick horizontal line that spans full width
    elements.append(Spacer(1, 12))
    from reportlab.graphics.shapes import Drawing, Line
    d = Drawing(500, 1)  # Increase width to span full page
    line = Line(0, 0, 500, 0)  # Full width line
    line.strokeColor = colors.black
    line.strokeWidth = 2  # Thick line
    d.add(line)
    elements.append(d)

    # Add space after line
    elements.append(Spacer(1, 12))

    # Add report title
    title = Paragraph('Laporan Produk', header_style)
    elements.append(title)
    elements.append(Spacer(1, 12))

    # Import datetime at the beginning of the function
    from datetime import datetime

    # Get data with filtering support
    produk_list = Produk.objects.all()

    # Apply filters if provided in GET parameters
    nama_produk = request.GET.get('nama_produk')
    harga_min = request.GET.get('harga_min')
    harga_max = request.GET.get('harga_max')

    if nama_produk:
        produk_list = produk_list.filter(namaProduk__icontains=nama_produk)

    if harga_min and harga_min.strip():
        try:
            harga_min = int(harga_min)
            produk_list = produk_list.filter(harga__gte=harga_min)
        except ValueError:
            pass

    if harga_max and harga_max.strip():
        try:
            harga_max = int(harga_max)
            produk_list = produk_list.filter(harga__lte=harga_max)
        except ValueError:
            pass

    # Create table data with auto-numbering
    data = [['No', 'Nama Produk', 'Harga', 'Stok',
             'Stok Minimum', 'Isi per Kemasan', 'Satuan']]

    for idx, produk in enumerate(produk_list, 1):
        data.append([
            str(idx),
            produk.namaProduk,
            f"Rp {produk.harga:,}",
            str(produk.stok),
            str(produk.stok_minimum),
            str(produk.isi_per_kemasan),
            produk.satuan
        ])

    # Create table with full width - adjust column widths to span full page
    # Adjusted to fill page
    table = Table(data, colWidths=[30, 100, 80, 60, 70, 80, 60])

    # Add style to table
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('ALIGN', (0, 0), (0, -1), 'CENTER'),  # Center align the 'No' column
    ]))

    # Add table to elements
    elements.append(table)

    # Signature section using 2-column table
    # Column 1 (330pt) empty, Column 2 (150pt) contains signature
    sig_data = [
        ['', f'Oesao, {datetime.now().strftime("%d %B %Y")}'],
        ['', ''],  # Empty row for signature space
        ['', ''],  # Additional empty row
        ['', '(Tius Punuf)']
    ]
    sig_table = Table(sig_data, colWidths=[330, 150])
    sig_table.setStyle(TableStyle([
        ('ALIGN', (1, 0), (1, -1), 'CENTER'),
        ('FONTNAME', (1, 0), (1, 0), 'Helvetica'),
        ('FONTNAME', (1, 3), (1, 3), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (1, 1), (1, 1), 30),  # Space for signature
    ]))
    elements.append(Spacer(1, 24))
    elements.append(sig_table)

    # Build PDF
    doc.build(elements)

    # Get the value of the BytesIO buffer and write it to response
    pdf = buffer.getvalue()
    buffer.close()

    # Create HTTP response
    from django.http import HttpResponse
    response = HttpResponse(pdf, content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="report_produk.pdf"'
    return response


def report_produksi_pdf(request):
    # Create a PDF document in memory
    buffer = io.BytesIO()

    # Create the PDF object, using the buffer as its "file."
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            topMargin=0.5*inch, bottomMargin=0.5*inch,
                            leftMargin=0.75*inch, rightMargin=0.75*inch)

    # Container for the 'Flowable' objects
    elements = []

    # Get sample stylesheet
    styles = getSampleStyleSheet()
    styleN = styles['Normal']
    styleH = styles['Heading1']

    # Custom styles for Kop Surat
    header_style = ParagraphStyle(
        'CustomHeader',
        parent=styles['Heading1'],
        fontSize=14,
        spaceAfter=6,
        alignment=1,  # Center alignment
    )

    subheader_style = ParagraphStyle(
        'CustomSubHeader',
        parent=styles['Normal'],
        fontSize=11,  # Slightly smaller font
        spaceAfter=6,
        alignment=1,
    )

    # Add Kop Surat
    elements.append(Paragraph('Mayckel Product', header_style))
    elements.append(
        Paragraph('Jl. Jurusan Oekabiti kode pos 85362', subheader_style))
    elements.append(Paragraph('Telp: +62 812-3456-7890', subheader_style))

    # Add thick horizontal line that spans full width
    elements.append(Spacer(1, 12))
    from reportlab.graphics.shapes import Drawing, Line
    d = Drawing(500, 1)  # Increase width to span full page
    line = Line(0, 0, 500, 0)  # Full width line
    line.strokeColor = colors.black
    line.strokeWidth = 2  # Thick line
    d.add(line)
    elements.append(d)

    # Add space after line
    elements.append(Spacer(1, 12))

    # Add report title
    title = Paragraph('Laporan Produksi', header_style)
    elements.append(title)
    elements.append(Spacer(1, 12))

    # Import datetime at the beginning of the function
    from datetime import datetime

    # Get data with filtering support
    produksi_list = Produksi.objects.select_related('idKaryawan').all()

    # Apply filters if provided in GET parameters
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    jenis_hasil = request.GET.get('jenis_hasil')

    if date_from and date_from.strip():  # Check if not empty string
        try:
            date_from_parsed = datetime.strptime(date_from, '%Y-%m-%d').date()
            produksi_list = produksi_list.filter(
                tanggalProduksi__gte=date_from_parsed)
        except ValueError:
            pass

    if date_to and date_to.strip():  # Check if not empty string
        try:
            date_to_parsed = datetime.strptime(date_to, '%Y-%m-%d').date()
            produksi_list = produksi_list.filter(
                tanggalProduksi__lte=date_to_parsed)
        except ValueError:
            pass

    if jenis_hasil:
        produksi_list = produksi_list.filter(jenisHasil=jenis_hasil)

    # Create table data with auto-numbering
    data = [['No', 'Tanggal', 'Jenis Hasil',
             'Jumlah Hasil', 'Satuan Hasil', 'Keterangan', 'Karyawan']]

    for idx, produksi in enumerate(produksi_list, 1):
        data.append([
            str(idx),
            produksi.tanggalProduksi.strftime('%d/%m/%Y'),
            produksi.jenisHasil,
            str(produksi.jumlahHasil),
            produksi.satuanHasil,
            produksi.keterangan or '-',
            produksi.idKaryawan.nama
        ])

    # Create table with full width - adjust column widths to span full page
    # Adjusted to fill page
    table = Table(data, colWidths=[30, 80, 80, 80, 80, 120, 70])

    # Add style to table
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('ALIGN', (0, 0), (0, -1), 'CENTER'),  # Center align the 'No' column
    ]))

    # Add table to elements
    elements.append(table)

    # Signature section using 2-column table
    # Column 1 (330pt) empty, Column 2 (150pt) contains signature
    sig_data = [
        ['', f'Oesao, {datetime.now().strftime("%d %B %Y")}'],
        ['', ''],  # Empty row for signature space
        ['', ''],  # Additional empty row
        ['', '(Tius Punuf)']
    ]
    sig_table = Table(sig_data, colWidths=[330, 150])
    sig_table.setStyle(TableStyle([
        ('ALIGN', (1, 0), (1, -1), 'CENTER'),
        ('FONTNAME', (1, 0), (1, 0), 'Helvetica'),
        ('FONTNAME', (1, 3), (1, 3), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (1, 1), (1, 1), 30),  # Space for signature
    ]))
    elements.append(Spacer(1, 24))
    elements.append(sig_table)

    # Build PDF
    doc.build(elements)

    # Get the value of the BytesIO buffer and write it to response
    pdf = buffer.getvalue()
    buffer.close()

    # Create HTTP response
    from django.http import HttpResponse
    response = HttpResponse(pdf, content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="report_produksi.pdf"'
    return response


# Define custom admin site


class CustomAdminSite(AdminSite):
    site_header = 'Mayckel Product Administration'
    site_title = 'Mayckel Product Admin'
    index_title = 'Welcome to Mayckel Product Administration'

    def index(self, request, extra_context=None):
        # Get the dashboard context data
        dashboard_context = admin_dashboard_context()

        # Add monthly revenue data for the chart
        from django.db.models import Sum
        from django.utils import timezone
        from datetime import datetime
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
        dashboard_context['labels'] = json.dumps(labels)
        dashboard_context['monthly_revenue'] = json.dumps(monthly_revenue)

        # Merge with any extra context provided
        if extra_context:
            dashboard_context.update(extra_context)

        return super().index(request, dashboard_context)


# Create an instance of the custom admin site
custom_admin_site = CustomAdminSite(name='custom_admin')

# Register the models with the custom admin site
custom_admin_site.register(Karyawan)
custom_admin_site.register(BahanBaku, BahanBakuAdmin)
custom_admin_site.register(Produk, ProdukAdmin)
custom_admin_site.register(Produksi, ProduksiAdmin)
# custom_admin_site.register(DetailProduksi, DetailProduksiAdmin)  # Hidden from admin interface as it's now an inline
custom_admin_site.register(Pelanggan)
custom_admin_site.register(Pemesanan, PemesananAdmin)
# custom_admin_site.register(DetailPemesanan, DetailPemesananAdmin)  # Hidden from admin interface as it's now an inline
custom_admin_site.register(Feedback, FeedbackAdmin)
