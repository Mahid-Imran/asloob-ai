import json
from pathlib import Path

import numpy as np

from src.semantic_model import (
    get_semantic_model
)


# =========================================================
# PATHS
# =========================================================

PROJECT_ROOT = (
    Path(__file__)
    .resolve()
    .parents[1]
)


OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "semantic"
    / "semantic_threshold_evaluation.json"
)


THRESHOLD_FILE = (
    PROJECT_ROOT
    / "data"
    / "semantic"
    / "semantic_threshold.json"
)


# =========================================================
# LABELED TEST PAIRS
# =========================================================
#
# label = 1
# Same meaning / paraphrase
#
# label = 0
# Different meaning
#
# =========================================================

TEST_PAIRS = [

    # =====================================================
    # POSITIVE / PARAPHRASE PAIRS
    # =====================================================

    {
        "label": 1,
        "query":
            "پاکستان میں مہنگائی بڑھنے سے لوگوں کی قوت خرید کم ہو رہی ہے۔",
        "passage":
            "بڑھتی ہوئی قیمتوں کی وجہ سے عوام کے لیے اشیاء خریدنا مشکل ہو گیا ہے۔"
    },

    {
        "label": 1,
        "query":
            "آن لائن تعلیم نے طلبہ کے لیے سیکھنے کے نئے مواقع پیدا کیے ہیں۔",
        "passage":
            "انٹرنیٹ کے ذریعے پڑھائی سے طالب علموں کو تعلیم حاصل کرنے کے مزید مواقع ملے ہیں۔"
    },

    {
        "label": 1,
        "query":
            "شدید گرمی کی وجہ سے لوگوں کو مشکلات کا سامنا ہے۔",
        "passage":
            "درجہ حرارت میں اضافے نے عوام کی روزمرہ زندگی مشکل بنا دی ہے۔"
    },

    {
        "label": 1,
        "query":
            "مسلسل بارشوں کی وجہ سے کئی علاقوں میں سیلاب آ گیا۔",
        "passage":
            "شدید بارش کے نتیجے میں مختلف علاقے زیر آب آ گئے۔"
    },

    {
        "label": 1,
        "query":
            "روزانہ ورزش انسان کی صحت بہتر بناتی ہے۔",
        "passage":
            "باقاعدگی سے جسمانی سرگرمی صحت کے لیے فائدہ مند ہوتی ہے۔"
    },

    {
        "label": 1,
        "query":
            "درخت ماحول کو صاف رکھنے میں اہم کردار ادا کرتے ہیں۔",
        "passage":
            "درخت ہوا کو بہتر بنانے اور ماحول کی حفاظت میں مدد کرتے ہیں۔"
    },

    {
        "label": 1,
        "query":
            "بے روزگاری نوجوانوں کے لیے ایک بڑا مسئلہ بن چکی ہے۔",
        "passage":
            "روزگار کے مواقع نہ ملنے کی وجہ سے نوجوان شدید مشکلات کا شکار ہیں۔"
    },

    {
        "label": 1,
        "query":
            "امتحانات کے دوران طلبہ ذہنی دباؤ محسوس کرتے ہیں۔",
        "passage":
            "طلبہ کو امتحانی دنوں میں اکثر ذہنی تناؤ کا سامنا کرنا پڑتا ہے۔"
    },

    {
        "label": 1,
        "query":
            "ٹیکنالوجی نے لوگوں کے کام کرنے کا طریقہ بدل دیا ہے۔",
        "passage":
            "جدید تکنیکی ترقی نے کام کے روایتی طریقوں میں بڑی تبدیلی پیدا کی ہے۔"
    },

    {
        "label": 1,
        "query":
            "صاف پانی انسانی صحت کے لیے ضروری ہے۔",
        "passage":
            "اچھی صحت برقرار رکھنے کے لیے محفوظ اور صاف پانی بہت اہم ہے۔"
    },

    {
        "label": 1,
        "query":
            "تمباکو نوشی پھیپھڑوں کو نقصان پہنچاتی ہے۔",
        "passage":
            "سگریٹ پینے سے پھیپھڑوں کی صحت بری طرح متاثر ہوتی ہے۔"
    },

    {
        "label": 1,
        "query":
            "مناسب نیند جسم اور دماغ کے لیے ضروری ہے۔",
        "passage":
            "صحت مند جسم اور ذہن کے لیے پوری نیند لینا بہت اہم ہے۔"
    },

    {
        "label": 1,
        "query":
            "کتابیں پڑھنے سے انسان کے علم میں اضافہ ہوتا ہے۔",
        "passage":
            "مطالعہ انسان کی معلومات اور علم کو بڑھانے میں مدد دیتا ہے۔"
    },

    {
        "label": 1,
        "query":
            "بارش کی کمی سے زرعی پیداوار متاثر ہوتی ہے۔",
        "passage":
            "کم بارش ہونے کی وجہ سے فصلوں کی پیداوار میں کمی آ سکتی ہے۔"
    },

    {
        "label": 1,
        "query":
            "موبائل فون کا زیادہ استعمال طلبہ کی پڑھائی متاثر کر سکتا ہے۔",
        "passage":
            "فون کا ضرورت سے زیادہ استعمال طالب علموں کی تعلیمی کارکردگی پر منفی اثر ڈال سکتا ہے۔"
    },

    {
        "label": 1,
        "query":
            "شمسی توانائی ماحول دوست توانائی کا ذریعہ ہے۔",
        "passage":
            "سورج سے حاصل ہونے والی توانائی صاف اور ماحول کے لیے بہتر ہوتی ہے۔"
    },

    {
        "label": 1,
        "query":
            "ویکسین بیماریوں سے بچاؤ میں مدد کرتی ہے۔",
        "passage":
            "حفاظتی ٹیکے مختلف بیماریوں کے خلاف تحفظ فراہم کرتے ہیں۔"
    },

    {
        "label": 1,
        "query":
            "متوازن غذا اچھی صحت کے لیے ضروری ہے۔",
        "passage":
            "صحت مند رہنے کے لیے مناسب اور متوازن خوراک لینا اہم ہے۔"
    },

    {
        "label": 1,
        "query":
            "فضائی آلودگی انسانی صحت کے لیے نقصان دہ ہے۔",
        "passage":
            "آلودہ ہوا لوگوں کی صحت پر منفی اثرات مرتب کرتی ہے۔"
    },

    {
        "label": 1,
        "query":
            "انٹرنیٹ نے معلومات تک رسائی آسان بنا دی ہے۔",
        "passage":
            "آن لائن ذرائع کی وجہ سے معلومات حاصل کرنا پہلے سے زیادہ آسان ہو گیا ہے۔"
    },


    # =====================================================
    # NEGATIVE / NON-PLAGIARISM PAIRS
    # =====================================================

    {
        "label": 0,
        "query":
            "پاکستان میں مہنگائی بڑھ رہی ہے۔",
        "passage":
            "پاکستان کی کرکٹ ٹیم اگلے ہفتے میچ کھیلے گی۔"
    },

    {
        "label": 0,
        "query":
            "آن لائن تعلیم طلبہ کے لیے فائدہ مند ہے۔",
        "passage":
            "اسکولوں میں موسم گرما کی چھٹیاں شروع ہو گئی ہیں۔"
    },

    {
        "label": 0,
        "query":
            "درجہ حرارت میں مسلسل اضافہ ہو رہا ہے۔",
        "passage":
            "کمپیوٹر میں نئی ہارڈ ڈرائیو نصب کی گئی ہے۔"
    },

    {
        "label": 0,
        "query":
            "شدید بارش سے کئی علاقوں میں سیلاب آیا۔",
        "passage":
            "شیئر مارکیٹ میں آج کاروبار میں تیزی رہی۔"
    },

    {
        "label": 0,
        "query":
            "ورزش صحت کے لیے فائدہ مند ہے۔",
        "passage":
            "ٹیلی ویژن پر نئی ڈرامہ سیریز شروع ہوئی ہے۔"
    },

    {
        "label": 0,
        "query":
            "درخت ماحول کو صاف رکھتے ہیں۔",
        "passage":
            "گاڑیوں کی قیمتوں میں اضافہ کر دیا گیا ہے۔"
    },

    {
        "label": 0,
        "query":
            "بے روزگاری نوجوانوں کا اہم مسئلہ ہے۔",
        "passage":
            "قومی ٹیم نے فائنل میچ جیت لیا۔"
    },

    {
        "label": 0,
        "query":
            "امتحانات طلبہ کے لیے دباؤ کا سبب بنتے ہیں۔",
        "passage":
            "کسانوں نے گندم کی فصل کی کٹائی شروع کر دی۔"
    },

    {
        "label": 0,
        "query":
            "ٹیکنالوجی نے کام کرنے کے طریقے بدل دیے ہیں۔",
        "passage":
            "ہسپتال میں مریضوں کے لیے نئی وارڈ بنائی گئی ہے۔"
    },

    {
        "label": 0,
        "query":
            "صاف پانی صحت کے لیے ضروری ہے۔",
        "passage":
            "انتخابات کے نتائج کا اعلان کل کیا جائے گا۔"
    },

    {
        "label": 0,
        "query":
            "تمباکو نوشی صحت کو نقصان پہنچاتی ہے۔",
        "passage":
            "نئی سڑک کی تعمیر کا منصوبہ مکمل ہو گیا ہے۔"
    },

    {
        "label": 0,
        "query":
            "اچھی نیند صحت کے لیے ضروری ہے۔",
        "passage":
            "مقامی بازار میں کپڑوں کی نئی دکان کھلی ہے۔"
    },

    {
        "label": 0,
        "query":
            "کتابیں انسان کے علم میں اضافہ کرتی ہیں۔",
        "passage":
            "شہر میں نئی بس سروس شروع کر دی گئی ہے۔"
    },

    {
        "label": 0,
        "query":
            "بارش کی کمی فصلوں کو متاثر کرتی ہے۔",
        "passage":
            "کرکٹ میچ میں کھلاڑی نے سنچری بنائی۔"
    },

    {
        "label": 0,
        "query":
            "موبائل فون کا زیادہ استعمال طلبہ کو متاثر کرتا ہے۔",
        "passage":
            "حکومت نے نئے بجٹ کا اعلان کیا ہے۔"
    },

    {
        "label": 0,
        "query":
            "شمسی توانائی ایک صاف توانائی ہے۔",
        "passage":
            "فٹ بال ٹیم نے نیا کوچ مقرر کیا ہے۔"
    },

    {
        "label": 0,
        "query":
            "ویکسین بیماریوں سے بچاتی ہے۔",
        "passage":
            "کارخانے میں نئی مشین نصب کی گئی ہے۔"
    },

    {
        "label": 0,
        "query":
            "متوازن غذا صحت کے لیے ضروری ہے۔",
        "passage":
            "مقامی عدالت نے مقدمے کا فیصلہ سنا دیا۔"
    },

    {
        "label": 0,
        "query":
            "فضائی آلودگی صحت کے لیے نقصان دہ ہے۔",
        "passage":
            "پاکستان نے نیا سیٹلائٹ خلا میں بھیجا ہے۔"
    },

    {
        "label": 0,
        "query":
            "انٹرنیٹ سے معلومات حاصل کرنا آسان ہے۔",
        "passage":
            "کسانوں نے کپاس کی نئی فصل کاشت کی ہے۔"
    }
]


# =========================================================
# METRICS
# =========================================================

def calculate_metrics(
    labels,
    scores,
    threshold
):

    tp = 0
    fp = 0
    tn = 0
    fn = 0


    for label, score in zip(
        labels,
        scores
    ):

        predicted = (
            1
            if score >= threshold
            else 0
        )


        if label == 1 and predicted == 1:
            tp += 1

        elif label == 0 and predicted == 1:
            fp += 1

        elif label == 0 and predicted == 0:
            tn += 1

        elif label == 1 and predicted == 0:
            fn += 1


    precision = (
        tp / (tp + fp)
        if (tp + fp) > 0
        else 0
    )


    recall = (
        tp / (tp + fn)
        if (tp + fn) > 0
        else 0
    )


    accuracy = (
        (tp + tn)
        /
        len(labels)
    )


    f1 = (
        2
        *
        precision
        *
        recall
        /
        (precision + recall)

        if (
            precision + recall
        ) > 0

        else 0
    )


    return {
        "threshold":
            threshold,

        "tp":
            tp,

        "fp":
            fp,

        "tn":
            tn,

        "fn":
            fn,

        "precision":
            precision,

        "recall":
            recall,

        "accuracy":
            accuracy,

        "f1":
            f1
    }


# =========================================================
# MAIN
# =========================================================

def main():

    print()
    print("=" * 80)

    print(
        "ASLOOB - MODULE 2"
    )

    print(
        "PHASE 7: SEMANTIC THRESHOLD EVALUATION"
    )

    print("=" * 80)
    print()


    # -----------------------------------------------------
    # Load model
    # -----------------------------------------------------

    print(
        "Loading semantic model..."
    )


    model = get_semantic_model()


    # -----------------------------------------------------
    # Prepare text batches
    # -----------------------------------------------------

    query_texts = [

        "query: " + pair["query"]

        for pair in TEST_PAIRS
    ]


    passage_texts = [

        "passage: " + pair["passage"]

        for pair in TEST_PAIRS
    ]


    labels = np.array(

        [
            pair["label"]
            for pair in TEST_PAIRS
        ],

        dtype=np.int32
    )


    print(
        "Evaluation pairs:",
        len(TEST_PAIRS)
    )

    print(
        "Positive pairs:",
        int(labels.sum())
    )

    print(
        "Negative pairs:",
        int(
            len(labels)
            -
            labels.sum()
        )
    )

    print()


    # -----------------------------------------------------
    # Generate embeddings in batches
    # -----------------------------------------------------

    print(
        "Generating evaluation embeddings..."
    )


    query_embeddings = model.encode(

        query_texts,

        batch_size=32,

        normalize_embeddings=True,

        convert_to_numpy=True,

        show_progress_bar=True
    )


    passage_embeddings = model.encode(

        passage_texts,

        batch_size=32,

        normalize_embeddings=True,

        convert_to_numpy=True,

        show_progress_bar=True
    )


    # -----------------------------------------------------
    # Pairwise cosine scores
    # -----------------------------------------------------

    scores = np.sum(

        query_embeddings
        *
        passage_embeddings,

        axis=1
    )


    print()
    print("=" * 80)

    print(
        "PAIR SCORES"
    )

    print("=" * 80)


    pair_results = []


    for index, pair in enumerate(
        TEST_PAIRS,
        start=1
    ):

        score = float(
            scores[
                index - 1
            ]
        )


        pair_type = (
            "PARAPHRASE"
            if pair["label"] == 1
            else "NON-PLAGIARISM"
        )


        print()

        print(
            f"{index}. "
            f"{pair_type}"
        )

        print(
            f"Similarity: "
            f"{score * 100:.2f}%"
        )


        pair_results.append(
            {
                "index":
                    index,

                "label":
                    int(pair["label"]),

                "type":
                    pair_type,

                "query":
                    pair["query"],

                "passage":
                    pair["passage"],

                "similarity":
                    round(
                        score,
                        6
                    ),

                "similarity_percentage":
                    round(
                        score * 100,
                        2
                    )
            }
        )


    # =====================================================
    # TEST THRESHOLDS
    # =====================================================

    print()
    print("=" * 80)

    print(
        "THRESHOLD RESULTS"
    )

    print("=" * 80)


    threshold_results = []


    thresholds = np.arange(

        0.75,

        0.971,

        0.01
    )


    for threshold in thresholds:

        metrics = calculate_metrics(

            labels,
            scores,
            float(threshold)
        )


        threshold_results.append(
            metrics
        )


        print()

        print(
            f"Threshold: "
            f"{threshold:.2f}"
        )


        print(
            f"Accuracy: "
            f"{metrics['accuracy'] * 100:.2f}%"
        )


        print(
            f"Precision: "
            f"{metrics['precision'] * 100:.2f}%"
        )


        print(
            f"Recall: "
            f"{metrics['recall'] * 100:.2f}%"
        )


        print(
            f"F1: "
            f"{metrics['f1'] * 100:.2f}%"
        )


        print(
            f"FP: {metrics['fp']} "
            f"| FN: {metrics['fn']}"
        )


    # =====================================================
    # SELECT BEST THRESHOLD
    # =====================================================

    best = max(

        threshold_results,

        key=lambda item: (
            item["f1"],
            item["accuracy"],
            item["precision"]
        )
    )


    best_threshold = float(
        best["threshold"]
    )


    # =====================================================
    # SUMMARY
    # =====================================================

    print()
    print("=" * 80)

    print(
        "BEST INITIAL THRESHOLD"
    )

    print("=" * 80)


    print(
        "Threshold:",
        round(
            best_threshold,
            2
        )
    )


    print(
        "Threshold percentage:",
        f"{best_threshold * 100:.2f}%"
    )


    print(
        "Accuracy:",
        f"{best['accuracy'] * 100:.2f}%"
    )


    print(
        "Precision:",
        f"{best['precision'] * 100:.2f}%"
    )


    print(
        "Recall:",
        f"{best['recall'] * 100:.2f}%"
    )


    print(
        "F1:",
        f"{best['f1'] * 100:.2f}%"
    )


    print(
        "False positives:",
        best["fp"]
    )


    print(
        "False negatives:",
        best["fn"]
    )


    # =====================================================
    # SAVE FULL EVALUATION
    # =====================================================

    output = {

        "evaluation_pairs":
            len(TEST_PAIRS),

        "positive_pairs":
            int(labels.sum()),

        "negative_pairs":
            int(
                len(labels)
                -
                labels.sum()
            ),

        "best_threshold":
            round(
                best_threshold,
                4
            ),

        "best_threshold_percentage":
            round(
                best_threshold * 100,
                2
            ),

        "best_metrics": {

            "accuracy":
                round(
                    best["accuracy"],
                    4
                ),

            "precision":
                round(
                    best["precision"],
                    4
                ),

            "recall":
                round(
                    best["recall"],
                    4
                ),

            "f1":
                round(
                    best["f1"],
                    4
                ),

            "false_positives":
                best["fp"],

            "false_negatives":
                best["fn"]
        },

        "pairs":
            pair_results,

        "threshold_results":
            threshold_results
    }


    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(

            output,

            file,

            ensure_ascii=False,

            indent=2
        )


    # =====================================================
    # SAVE THRESHOLD CONFIG
    # =====================================================

    threshold_config = {

        "semantic_threshold":
            round(
                best_threshold,
                4
            ),

        "semantic_threshold_percentage":
            round(
                best_threshold * 100,
                2
            ),

        "model":
            "intfloat/multilingual-e5-small",

        "evaluation_pairs":
            len(TEST_PAIRS),

        "note":
            (
                "Initial threshold from controlled "
                "Urdu evaluation. Final FYP evaluation "
                "should use a larger manually reviewed "
                "dataset."
            )
    }


    with open(
        THRESHOLD_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(

            threshold_config,

            file,

            ensure_ascii=False,

            indent=2
        )


    print()
    print(
        "Full evaluation saved to:"
    )

    print(
        OUTPUT_FILE
    )


    print()

    print(
        "Threshold configuration saved to:"
    )

    print(
        THRESHOLD_FILE
    )


    print()
    print("=" * 80)

    print(
        "PHASE 7 INITIAL THRESHOLD EVALUATION COMPLETE"
    )

    print("=" * 80)


if __name__ == "__main__":

    main()