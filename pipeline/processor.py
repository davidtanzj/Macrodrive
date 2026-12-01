import sqlite3
from storage.db import connect_database

from classification.classifier import classify_article

from classification.relevance import (
    calculate_relevance
)

from storage.database import (
    create_database,
    clear_classifications,
    get_unclassified_articles,
    get_label_ids,
    ensure_label_id,
    save_article_labels,
    save_relevance_batch
)


DATABASE_NAME = "Macrodrive.db"


def ensure_relevance_columns():

    connection = connect_database()

    cursor = connection.cursor()

    cursor.execute("""
        PRAGMA table_info(articles)
    """)

    columns = [
        column[1]
        for column in cursor.fetchall()
    ]

    if "macro_relevant" not in columns:

        cursor.execute("""
            ALTER TABLE articles
            ADD COLUMN macro_relevant INTEGER
        """)

    if "relevance_score" not in columns:

        cursor.execute("""
            ALTER TABLE articles
            ADD COLUMN relevance_score INTEGER
        """)

    connection.commit()
    connection.close()


def get_articles():

    return get_unclassified_articles()


BATCH_SIZE = 50


def flush_batch(
    connection,
    relevance_rows,
    category_rows,
    done,
    total
):

    # Relevance and themes for a batch go in one transaction, so a run
    # that is cancelled partway keeps every finished batch and the next
    # run picks up the rest (they still have macro_relevant IS NULL).
    save_relevance_batch(connection, relevance_rows)
    save_article_labels(connection, "categories", category_rows)
    connection.commit()

    relevance_rows.clear()
    category_rows.clear()

    print(
        f"Saved progress: {done}/{total}",
        flush=True
    )


def process_articles():

    create_database()

    ensure_relevance_columns()

    articles = get_articles()

    relevant_count = 0
    irrelevant_count = 0
    classified_count = 0
    unclassified_relevant = 0

    print(
        f"\nProcessing "
        f"{len(articles)} NEW/UNCLASSIFIED articles...\n"
    )

    connection = connect_database()

    category_ids = get_label_ids(connection, "categories")

    relevance_rows = []
    category_rows = []

    try:

        for index, article in enumerate(
            articles,
            start=1
        ):

            article_id = article[0]
            source = article[1]
            title = article[2]
            body_text = article[4] or ""

            print("=" * 70)
            print(f"ARTICLE {article_id}")
            print(f"Source: {source}")
            print(f"Title: {title}")

            # ------------------------------------
            # RELEVANCE
            # ------------------------------------

            relevance = calculate_relevance(
                title,
                body_text
            )

            relevance_rows.append((
                article_id,
                relevance["relevant"],
                relevance["score"]
            ))

            if not relevance["relevant"]:

                irrelevant_count += 1

                print("Status: NOT MACRO RELEVANT")
                print(f"Relevance score: {relevance['score']}")

            else:

                relevant_count += 1

                print("Status: MACRO RELEVANT")
                print(f"Relevance score: {relevance['score']}")

                # ------------------------------------
                # CLASSIFICATION
                # ------------------------------------

                results = classify_article(
                    title,
                    body_text
                )

                if not results:

                    unclassified_relevant += 1

                    print("Topics: None detected")

                else:

                    classified_count += 1

                    print("Topics:")

                    for result in results:

                        category = result["category"]
                        score = result["score"]

                        print(f"  - {category} (score: {score})")

                        category_rows.append((
                            article_id,
                            ensure_label_id(
                                connection,
                                "categories",
                                category,
                                category_ids
                            ),
                            score
                        ))

            if index % BATCH_SIZE == 0:
                flush_batch(
                    connection,
                    relevance_rows,
                    category_rows,
                    index,
                    len(articles)
                )

        if relevance_rows:
            flush_batch(
                connection,
                relevance_rows,
                category_rows,
                len(articles),
                len(articles)
            )

    finally:
        connection.close()

    print()
    print("=" * 70)
    print("Macrodrive PROCESSING REPORT")
    print("=" * 70)

    print(
        f"Articles processed:       "
        f"{len(articles)}"
    )

    print(
        f"Macro relevant:           "
        f"{relevant_count}"
    )

    print(
        f"Not macro relevant:       "
        f"{irrelevant_count}"
    )

    print(
        f"Relevant + classified:    "
        f"{classified_count}"
    )

    print(
        f"Relevant but unclassified:"
        f" {unclassified_relevant}"
    )

    print("=" * 70)


if __name__ == "__main__":

    process_articles()
