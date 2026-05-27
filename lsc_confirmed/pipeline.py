
import config
import bg_remove
import generate_promo


def run(img_path):
    config.require_keys()

    if not config.EMBEDDING_PARQUET.exists():
        raise FileNotFoundError(
            f"임베딩 인덱스 없음: {config.EMBEDDING_PARQUET}. "
            "먼저 'python build_db.py' 를 실행하세요."
        )

    print("=== Step 1: 배경 제거 ===")
    bg_remove.remove_background(
        str(img_path),
        str('배경제거.jpg'),
    )

    generate_promo.generate('배경제거.jpg', 'generated')

    print(f"\n완료: {config.GENERATED_IMG}")


if __name__ == "__main__":
    run('가구원본.jpg')
