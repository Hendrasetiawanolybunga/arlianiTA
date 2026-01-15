#!/usr/bin/env python
import os
import sys
import django
from django.conf import settings
from datetime import date, timedelta

# Setup Django
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'arlinSkripsi.settings')
django.setup()

from core.models import Karyawan, Pelanggan, Produk, Produksi, DetailProduksi

def flush_existing_data():
    """Delete all existing data to avoid duplicates"""
    print("Flushing existing data...")
    DetailProduksi.objects.all().delete()
    Produksi.objects.all().delete()
    Produk.objects.all().delete()
    Karyawan.objects.all().delete()
    Pelanggan.objects.all().delete()
    print("Existing data flushed.")

def create_karyawan():
    """Create karyawan data"""
    print("Creating Karyawan data...")
    karyawan_data = [
        {"nama": "Budi Operasional", "username": "budi", "password": "password123"},
        {"nama": "Siti Produksi", "username": "siti", "password": "password123"}
    ]
    
    for data in karyawan_data:
        karyawan, created = Karyawan.objects.get_or_create(
            username=data["username"],
            defaults=data
        )
        if created:
            print(f"Created Karyawan: {karyawan.nama}")
        else:
            print(f"Karyawan already exists: {karyawan.nama}")

def create_pelanggan():
    """Create pelanggan data"""
    print("Creating Pelanggan data...")
    pelanggan_data = [
        {"namaPelanggan": "Andi Customer", "alamat": "Kota A", "noTelp": "0811111111", "username": "andi", "password": "password123"},
        {"namaPelanggan": "Budi Customer", "alamat": "Kota B", "noTelp": "0822222222", "username": "budi_customer", "password": "password123"},
        {"namaPelanggan": "Cici Customer", "alamat": "Kota C", "noTelp": "0833333333", "username": "cici", "password": "password123"},
        {"namaPelanggan": "Dedi Customer", "alamat": "Kota D", "noTelp": "0844444444", "username": "dedi", "password": "password123"},
        {"namaPelanggan": "Eka Customer", "alamat": "Kota E", "noTelp": "0855555555", "username": "eka", "password": "password123"}
    ]
    
    for data in pelanggan_data:
        pelanggan, created = Pelanggan.objects.get_or_create(
            username=data["username"],
            defaults=data
        )
        if created:
            print(f"Created Pelanggan: {pelanggan.namaPelanggan}")
        else:
            print(f"Pelanggan already exists: {pelanggan.namaPelanggan}")


def main():
    print("Starting seed data generation...")
    flush_existing_data()
    create_karyawan()
    create_pelanggan()
    create_produk_bahan_baku()
    create_produk_jadi()
    create_produksi_and_details()
    print("Seed data generation completed successfully!")

if __name__ == "__main__":
    main()