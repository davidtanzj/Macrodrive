from storage.db import connect_database

from classification.regiondetector import detect_regions

from storage.database import (
    create_database,
    clear_regions,
    get_unprocessed_region_articles,
    get_label_ids,
    ensure_label_id,
    save_article_labels,
    mark_regions_processed
)


BATCH_SIZE = 50


def get_articles():

    return get_unprocessed_region_articles()


def flush_batch(connection, region_rows, processed_ids, done, total):

    # Region links and the "processed" flag for a batch go in one
    # transaction, so a cancelled run keeps every finished batch and
    # the next run picks up the articles that are still unprocessed.
    save_article_labels(connection, "regions", region_rows)
    mark_regions_processed(connection, processed_ids)
    connection.commit()

    region_rows.clear()
    processed_ids.clear()

    print(f"Saved progress: {done}/{total}", flush=True)


def process_regions():

    # Make sure database tables exist
    create_database()

    # Get only articles not yet region-processed.
    articles = get_articles()

    print(
        f"\nProcessing regions for "
        f"{len(articles)} articles...\n"
    )

    articles_with_regions = 0
    articles_without_regions = 0

    connection = connect_database()

    region_ids = get_label_ids(connection, "regions")

    region_rows = []
    processed_ids = []

    try:

        for index, article in enumerate(articles, start=1):

            article_id = article[0]
            source = article[1]
            title = article[2]
            body_text = article[4] or ""

            # Detect regions
            regions = detect_regions(
                title,
                body_text
            )

            print("----------------------------------------")
            print(f"ID: {article_id}")
            print(f"Source: {source}")
            print(f"Title: {title}")
            print("Regions:")

            if not regions:

                print("  - None")

                articles_without_regions += 1

            else:

                articles_with_regions += 1

                for result in regions:

                    region = result["region"]
                    score = result["score"]

                    print(f"  - {region} (score: {score})")

                    region_rows.append((
                        article_id,
                        ensure_label_id(
                            connection,
                            "regions",
                            region,
                            region_ids
                        ),
                        score
                    ))

            processed_ids.append(article_id)

            if index % BATCH_SIZE == 0:
                flush_batch(
                    connection,
                    region_rows,
                    processed_ids,
                    index,
                    len(articles)
                )

        if processed_ids:
            flush_batch(
                connection,
                region_rows,
                processed_ids,
                len(articles),
                len(articles)
            )

    finally:
        connection.close()

    # Final report
    print("\n========================================")
    print("REGION REPORT")
    print("========================================")
    print(
        f"Articles processed:     "
        f"{len(articles)}"
    )
    print(
        f"With region detected:   "
        f"{articles_with_regions}"
    )
    print(
        f"Without region:         "
        f"{articles_without_regions}"
    )
    print("========================================")


if __name__ == "__main__":

    process_regions()
