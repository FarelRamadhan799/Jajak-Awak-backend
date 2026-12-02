try:
    with open('backup_data.json', 'r', encoding='latin-1') as f:
        isi_data = f.read()

    with open('backup_data_fixed.json', 'w', encoding='utf-8') as f:
        f.write(isi_data)

    print("Berhasil! File backup_data_fixed.json sudah dibuat.")
except Exception as e:
    print("Terjadi error:", e)