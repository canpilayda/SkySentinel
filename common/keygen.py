"""16 baytlık rastgele anahtar üretir ve hex olarak yazar."""
import secrets

if __name__ == "__main__":
    print(secrets.token_hex(16).upper())
