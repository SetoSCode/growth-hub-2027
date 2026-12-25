from werkzeug.security import generate_password_hash
from db import get_db_connection

# Silakan ganti sesuai data dan password pilihanmu
username = "seto"
password_asli = "setoweb2027"
full_name = "Seto Sulistyo Nugroho"
headline = "Software Engineering Student & Public Speaker"
bio = "Mahasiswa Teknik Informatika yang fokus di Software Engineering dan aktif di dunia public speaking."

password_hash = generate_password_hash(password_asli)

conn = get_db_connection()
cursor = conn.cursor()

sql = """
INSERT INTO users (username, password_hash, full_name, headline, bio)
VALUES (%s, %s, %s, %s, %s)
"""

try:
    cursor.execute(sql, (username, password_hash, full_name, headline, bio))
    conn.commit()
    print("Akun admin berhasil dibuat!")
except Exception as e:
    print(f"Gagal membuat akun: {e}")
finally:
    cursor.close()
    conn.close()