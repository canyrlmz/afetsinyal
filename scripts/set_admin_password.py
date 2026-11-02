"""Afet Yardım demosu: yönetici ekle / şifre değiştir / sil (şifre ekranda görünmez, yalnızca özeti kaydedilir).

    D:\\HumAID\\.venv\\Scripts\\python.exe D:\\HumAID\\humaid_agent\\scripts\\set_admin_password.py
    ... set_admin_password.py --sil kullanici_adi
Kayıt: D:\\HumAID\\demo_data\\yoneticiler.toml (repo dışında).
"""
import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo"))
from auth import MIN_PASSWORD, USERNAME_RE, hash_password, load_users, save_users, users_file  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sil", metavar="KULLANICI", help="bu yöneticiyi sil")
    ap.add_argument("--dosya", default=users_file())
    args = ap.parse_args()
    users = load_users(args.dosya)

    if args.sil:
        if users.pop(args.sil.lower(), None) is None:
            sys.exit(f"'{args.sil}' adlı yönetici yok.")
        save_users(users, args.dosya)
        print(f"'{args.sil}' silindi.")
        return

    user = (input("Kullanıcı adı [yonetici]: ").strip() or "yonetici").lower()
    if not USERNAME_RE.match(user):
        sys.exit("Kullanıcı adı 3-32 karakter olmalı (küçük harf, rakam, . _ -).")
    pw = getpass.getpass(f"Şifre (en az {MIN_PASSWORD} karakter, ekranda görünmez): ")
    if len(pw) < MIN_PASSWORD:
        sys.exit("Şifre çok kısa.")
    if getpass.getpass("Şifre (tekrar): ") != pw:
        sys.exit("Şifreler aynı değil.")
    action = "güncellendi" if user in users else "eklendi"
    users[user] = hash_password(pw)
    save_users(users, args.dosya)
    print(f"'{user}' {action}. Kayıt: {args.dosya}")


if __name__ == "__main__":
    main()
