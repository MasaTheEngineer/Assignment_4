
import csv
import json
from getpass import getpass
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
import pymongo


folder = Path(__file__).resolve().parent
sales_file = folder / "Sales_transactions_2022_2025.csv"
pending_file = folder / "pending_sales_edit.json"
database = "assignment_4"
mongo_url = "mongodb://localhost:27017"















def statistics():
    pg.execute("SELECT transaction_id FROM fact_transactions")
    a = {r["transaction_id"] for r in pg.fetchall()}
    b = set(mongo.distinct("_id"))
    print("PostgreSQL total:", len(a), " MongoDB total:", len(b))
    print("PostgreSQL only:", len(a - b))
    print("MongoDB only:", len(b - a))
    print("Shared:", len(a & b))
    print("Unique transactions:", len(a | b))


def print_pg(tid):
    if tid:
        pg.execute("SELECT * FROM sales WHERE transaction_id = %s", (tid,))
    else:
        pg.execute("SELECT * FROM sales")
    for row in pg.fetchall():
        yield {key: value for key, value in row.items() if not key.endswith("_key")}


def print_mongodb(tid):
    query = {"_id": tid} if tid else {}
    for row in mongo.find(query, {"_id": 0}):
        yield row


def search(choice):
    tid = input("Transaction ID (Enter for all): ").strip().upper()
    term = ""
    if not tid:
        term = input("Text in any field (Enter to browse all): ").strip().casefold()

    results = {}
    sources = []
    if choice in ("2", "4"):
        sources.append(("PostgreSQL", print_pg(tid)))
    if choice in ("3", "4"):
        sources.append(("MongoDB", print_mongodb(tid)))

    for name, rows in sources:
        for row in rows:
            if term and not any(term in str(v).casefold() for v in row.values() if v is not None):
                continue
            key = row["transaction_id"]
            if key in results:
                results[key] = ("Both", results[key][1])
            else:
                results[key] = (name, row)

    print("Matches:", len(results))
    for number, key in enumerate(sorted(results), 1):
        source, row = results[key]
        print(key, source, row["customer_name"], row["product_name"],
              row["sales_amount"], "Rating", row["customer_rating"])
        if tid or len(results) == 1:
            for field, value in sorted(row.items()):
                print(" ", field, "=", value)
        if number % 15 == 0 and number < len(results):
            if input("Enter for next page, q to stop: ").lower() == "q":
                break


def update_pg(tid, field, value):
    if field == "customer_rating":
        pg.execute("UPDATE fact_transactions SET customer_rating = %s WHERE transaction_id = %s",
                   (value, tid))
    else:
        pg.execute("UPDATE fact_transactions SET delivery_days = %s WHERE transaction_id = %s",
                   (value, tid))
    if pg.rowcount != 1:
        raise ValueError("Transaction missing from PostgreSQL.")


def update_mongo(tid, field, value):
    result = mongo.update_one({"_id": tid}, {"$set": {field: value}})
    if result.matched_count != 1:
        raise ValueError("Transaction missing from MongoDB.")


def replicate_data():
    
    if not pending_file.exists():
        print("No pending changes.")
        return
    edit = json.loads(pending_file.read_text(encoding="utf-8"))
    field = edit["field"]
    if field not in ("customer_rating", "delivery_days"):
        raise ValueError("Invalid pending field.")
    for target in edit["targets"]:
        if target == "PostgreSQL":
            update_pg(edit["id"], field, edit["value"])
        elif target == "MongoDB":
            update_mongo(edit["id"], field, edit["value"])
        else:
            raise ValueError("Unknown database.")
        print("Saved in", target)
    pending_file.unlink()


def edit_transaction(source):
    if pending_file.exists():
        print("Retry the previous edit with option 7 first.")
        return
    tid = input("Transaction ID: ").strip().upper()
    if source == "PostgreSQL":
        row = next(print_pg(tid), None) if tid else None
        other = "MongoDB"
    else:
        row = next(print_mongodb(tid), None) if tid else None
        other = "PostgreSQL"
    if not row:
        print("Transaction not found.")
        return

    targets = [source]
    if row["is_shared"]:
        targets.append(other)
    print("Updating", " and ".join(targets))
    print("1) Customer rating", row["customer_rating"])
    print("2) Delivery days", row["delivery_days"])
    choice = input("Field to change (Enter to cancel): ").strip()
    if choice not in ("1", "2"):
        return
    field = "customer_rating" if choice == "1" else "delivery_days"
    value = int(input("New whole number: "))
    if field == "customer_rating" and not 1 <= value <= 5:
        raise ValueError("Rating must be 1 to 5.")
    if field == "delivery_days" and not 0 <= value <= 2147483647:
        raise ValueError("Enter a non-negative PostgreSQL integer.")

    
    edit = {"id": tid, "field": field, "value": value, "targets": targets}
    temporary = pending_file.with_suffix(".tmp")
    temporary.write_text(json.dumps(edit), encoding="utf-8")
    temporary.replace(pending_file)
    replicate_data()


def main_menu():
    print("\n--- Sales database ---")
    print("1) Import files ")
    print("2) Search PostgreSQL")
    print("3) Search MongoDB")
    print("4) Search both")
    print("5) Edit in PostgreSQL")
    print("6) Edit in MongoDB")
    print("7) Database statistics")
    print("0) Quit")


def main():
    while True:
        main_menu()
        if pending_file.exists():
            print("Pending edit. Copies may differ. Use 7 to retry.")
        choice = input("Your choice: ").strip()
        try:
            if choice == "1":
                print("")
                #initialize_dbs()
            elif choice in ("2", "3", "4"):
                search(choice)
            elif choice == "5":
                edit_transaction("PostgreSQL")
            elif choice == "6":
                edit_transaction("MongoDB")
            
            elif choice == "7":
                statistics()
            elif choice == "0":
                return
            else:
                print("Not a valid option.")
        except (psycopg.Error, pymongo.errors.PyMongoError, OSError, ValueError, KeyError) as error:
            print("Could not finish:", error)
            if postgres_db.closed:
                print("Restore PostgreSQL and restart the program.")
                return


if __name__ == "__main__":
    try:
        with psycopg.connect(host="localhost", port=5432, dbname=database,
                             user="postgres", password="Password",
                             autocommit=True, row_factory=dict_row, connect_timeout=5) as postgres_db:
            with postgres_db.cursor() as pg:
                with pymongo.MongoClient(mongo_url, serverSelectionTimeoutMS=5000) as client:
                    mongo = client[database]["sales_transactions"]
                    pg.execute("CREATE SCHEMA IF NOT EXISTS sales_app")
                    pg.execute("SET search_path TO sales_app")
                    #create_tables()
                    main()
    except (psycopg.Error, pymongo.errors.PyMongoError) as error:
        print("Check database settings and permissions:", error)
    except (KeyboardInterrupt, EOFError):
        print("\nProgram closed.")
