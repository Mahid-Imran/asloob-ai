from src.semantic_model import (
    get_semantic_model,
    create_query_embedding,
    compare_semantic_similarity,
    EMBEDDING_SIZE
)


# =========================================================
# TEST DATA
# =========================================================

TEST_PAIRS = [

    # -----------------------------------------------------
    # Test 1: Almost same meaning
    # -----------------------------------------------------

    {
        "name":
            "Strong paraphrase",

        "query":
            "پاکستان میں مہنگائی میں مسلسل اضافہ ہو رہا ہے۔",

        "passage":
            "ملک میں اشیاء کی قیمتیں مسلسل بڑھ رہی ہیں۔"
    },


    # -----------------------------------------------------
    # Test 2: Similar meaning
    # -----------------------------------------------------

    {
        "name":
            "Semantic paraphrase",

        "query":
            "بڑھتی ہوئی قیمتوں نے عوام کی قوت خرید کم کر دی ہے۔",

        "passage":
            "مہنگائی کے باعث لوگوں کے لیے ضروری اشیاء خریدنا مشکل ہو گیا ہے۔"
    },


    # -----------------------------------------------------
    # Test 3: Education paraphrase
    # -----------------------------------------------------

    {
        "name":
            "Education paraphrase",

        "query":
            "آن لائن تعلیم نے طلبہ کے لیے سیکھنے کے نئے مواقع پیدا کیے ہیں۔",

        "passage":
            "انٹرنیٹ کے ذریعے پڑھائی سے طالب علموں کو تعلیم حاصل کرنے کے مزید مواقع ملے ہیں۔"
    },


    # -----------------------------------------------------
    # Test 4: Same broad topic but different meaning
    # -----------------------------------------------------

    {
        "name":
            "Same topic, different statement",

        "query":
            "پاکستان میں مہنگائی میں مسلسل اضافہ ہو رہا ہے۔",

        "passage":
            "پاکستان کی کرکٹ ٹیم اگلے ہفتے میچ کھیلے گی۔"
    },


    # -----------------------------------------------------
    # Test 5: Completely unrelated
    # -----------------------------------------------------

    {
        "name":
            "Completely unrelated",

        "query":
            "موسم بہت گرم ہو گیا ہے۔",

        "passage":
            "کمپیوٹر میں نئی ہارڈ ڈرائیو نصب کی گئی ہے۔"
    }
]


# =========================================================
# MAIN
# =========================================================

def main():

    print()
    print("=" * 70)

    print(
        "ASLOOB - MODULE 2"
    )

    print(
        "PHASE 1: URDU SEMANTIC MODEL TEST"
    )

    print("=" * 70)
    print()


    # -----------------------------------------------------
    # Load model
    # -----------------------------------------------------

    model = get_semantic_model()


    print()
    print(
        "Model:",
        model
    )


    # -----------------------------------------------------
    # Check vector size
    # -----------------------------------------------------

    sample_embedding = (
        create_query_embedding(
            "یہ ایک آزمائشی اردو جملہ ہے۔"
        )
    )


    print()
    print(
        "Embedding shape:",
        sample_embedding.shape
    )


    print(
        "Expected dimension:",
        EMBEDDING_SIZE
    )


    if (
        len(sample_embedding)
        ==
        EMBEDDING_SIZE
    ):

        print(
            "Vector dimension test: PASS"
        )

    else:

        print(
            "Vector dimension test: FAIL"
        )


    print()
    print("=" * 70)

    print(
        "SEMANTIC SIMILARITY TESTS"
    )

    print("=" * 70)


    # -----------------------------------------------------
    # Compare sentences
    # -----------------------------------------------------

    for index, test in enumerate(
        TEST_PAIRS,
        start=1
    ):

        score = (
            compare_semantic_similarity(

                test["query"],

                test["passage"]
            )
        )


        percentage = (
            score
            *
            100
        )


        print()
        print(
            f"TEST {index}: "
            f"{test['name']}"
        )

        print("-" * 70)


        print(
            "Query:"
        )

        print(
            test["query"]
        )


        print()


        print(
            "Passage:"
        )

        print(
            test["passage"]
        )


        print()


        print(
            f"Raw similarity: "
            f"{score:.4f}"
        )


        print(
            f"Similarity display: "
            f"{percentage:.2f}%"
        )


        print("-" * 70)


    print()
    print("=" * 70)

    print(
        "PHASE 1 TEST COMPLETED"
    )

    print("=" * 70)


if __name__ == "__main__":

    main()