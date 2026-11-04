"""Demo stub. Replaced by the real frontend once the case is known (04.12.)."""

from core import model


def main() -> None:
    print("=" * 50)
    print(" pythia-hack-apertus-basel - demo stub")
    print("=" * 50)
    print("The case follows on 04.12. This stub only checks the setup.\n")

    if model.is_configured():
        print("[ok]   Model settings found in .env (APERTUS_MODEL).")
    else:
        print("[info] No model settings in .env yet - fill them in to call Apertus.")
    print("\nSetup works. You're ready.")


if __name__ == "__main__":
    main()
