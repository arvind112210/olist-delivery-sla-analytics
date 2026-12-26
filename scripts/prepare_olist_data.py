import os
import numpy as np
import pandas as pd

RAW_DIR = os.path.join("data", "raw")
OUT_DIR = os.path.join("data", "processed")
os.makedirs(OUT_DIR, exist_ok=True)


def main():
    orders = pd.read_csv(os.path.join(RAW_DIR, "olist_orders_dataset.csv"))
    items = pd.read_csv(os.path.join(RAW_DIR, "olist_order_items_dataset.csv"))
    reviews = pd.read_csv(os.path.join(RAW_DIR, "olist_order_reviews_dataset.csv"))
    customers = pd.read_csv(os.path.join(RAW_DIR, "olist_customers_dataset.csv"))
    products = pd.read_csv(os.path.join(RAW_DIR, "olist_products_dataset.csv"))
    trans = pd.read_csv(os.path.join(RAW_DIR, "product_category_name_translation.csv"))

    print("=== RAW DATA AUDIT ===")
    print(f"Orders:    {len(orders):,} (unique order_id: {orders['order_id'].nunique():,})")
    print(f"Items:     {len(items):,} (unique orders with items: {items['order_id'].nunique():,})")
    print(f"Reviews:   {len(reviews):,} (unique orders with reviews: {reviews['order_id'].nunique():,})")
    print(f"Customers: {len(customers):,} (unique people: {customers['customer_unique_id'].nunique():,})")
    multi_rev = (reviews.groupby("order_id").size() > 1).sum()
    print(f"Orders with multiple reviews (fan-out risk): {multi_rev:,}")

    # Parse timestamps
    ts_cols = [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
    for col in ts_cols:
        orders[col] = pd.to_datetime(orders[col], errors="coerce")
    items["shipping_limit_date"] = pd.to_datetime(items["shipping_limit_date"], errors="coerce")
    reviews["review_creation_date"] = pd.to_datetime(reviews["review_creation_date"], errors="coerce")

    # Map Portuguese category names to English (with fallback for 2 untranslated categories)
    extra_trans = {
        "pc_gamer": "pc_gamer",
        "portateis_cozinha_e_preparadores_de_alimentos_e_cafe": "portable_kitchen_appliances",
    }
    trans_map = dict(zip(trans["product_category_name"], trans["product_category_name_english"]))
    trans_map.update(extra_trans)
    products["category_en"] = products["product_category_name"].map(trans_map).fillna("unknown")

    # Join products onto items, then aggregate strictly to order grain
    items_prod = items.merge(
        products[["product_id", "category_en", "product_weight_g"]],
        on="product_id",
        how="left",
    )
    items_prod["category_en"] = items_prod["category_en"].fillna("unknown")

    # Primary category = highest-priced item in each order
    primary_cat = (
        items_prod.sort_values(["order_id", "price"], ascending=[True, False])
        .drop_duplicates("order_id")[["order_id", "category_en"]]
        .rename(columns={"category_en": "primary_category"})
    )

    order_items_agg = (
        items_prod.groupby("order_id", as_index=False)
        .agg(
            item_count=("order_item_id", "count"),
            seller_count=("seller_id", "nunique"),
            order_value=("price", "sum"),
            freight_value=("freight_value", "sum"),
            total_weight_g=("product_weight_g", "sum"),
            max_shipping_limit_date=("shipping_limit_date", "max"),
        )
        .merge(primary_cat, on="order_id", how="left")
    )

    # Deduplicate reviews to latest review per order to prevent join multiplication
    reviews_dedup = (
        reviews.sort_values("review_creation_date")
        .drop_duplicates("order_id", keep="last")[["order_id", "review_score", "review_creation_date"]]
    )

    # Assemble order-grain master table
    master = (
        orders.merge(
            customers[["customer_id", "customer_unique_id", "customer_city", "customer_state"]],
            on="customer_id",
            how="left",
        )
        .merge(order_items_agg, on="order_id", how="left")
        .merge(reviews_dedup, on="order_id", how="left")
    )

    # Delivery & SLA metrics
    master["total_order_value"] = master["order_value"] + master["freight_value"]
    master["freight_to_price_ratio"] = np.where(
        master["order_value"] > 0,
        master["freight_value"] / master["order_value"],
        np.nan,
    )

    master["approval_hours"] = (
        (master["order_approved_at"] - master["order_purchase_timestamp"]).dt.total_seconds() / 3600.0
    )
    master["delivery_days"] = (
        (master["order_delivered_customer_date"] - master["order_purchase_timestamp"]).dt.total_seconds() / 86400.0
    )
    master["estimated_days"] = (
        (master["order_estimated_delivery_date"] - master["order_purchase_timestamp"]).dt.total_seconds() / 86400.0
    )
    master["delay_days"] = (
        (master["order_delivered_customer_date"] - master["order_estimated_delivery_date"]).dt.total_seconds() / 86400.0
    )
    master["seller_handoff_days"] = (
        (master["order_delivered_carrier_date"] - master["order_purchase_timestamp"]).dt.total_seconds() / 86400.0
    )
    master["carrier_transit_days"] = (
        (master["order_delivered_customer_date"] - master["order_delivered_carrier_date"]).dt.total_seconds() / 86400.0
    )

    # Valid delivered flag: status == delivered + valid non-negative delivery timestamps
    valid_delivered = (
        (master["order_status"] == "delivered")
        & master["order_delivered_customer_date"].notna()
        & (master["delivery_days"] >= 0)
    )
    master["is_valid_delivered"] = valid_delivered.astype(int)

    # SLA & root-cause flags
    master["is_late"] = np.where(
        valid_delivered,
        (master["order_delivered_customer_date"] > master["order_estimated_delivery_date"]).astype(int),
        np.nan,
    )
    master["seller_missed_limit"] = np.where(
        valid_delivered & master["order_delivered_carrier_date"].notna() & master["max_shipping_limit_date"].notna(),
        (master["order_delivered_carrier_date"] > master["max_shipping_limit_date"]).astype(int),
        np.nan,
    )

    def classify_delay(row):
        if row["is_valid_delivered"] != 1:
            return "Not Delivered"
        if row["is_late"] == 0:
            return "On-Time"
        if row["seller_missed_limit"] == 1:
            return "Seller Handoff Late"
        return "Carrier Transit Late"

    master["sla_attribution"] = master.apply(classify_delay, axis=1)
    master["order_month"] = master["order_purchase_timestamp"].dt.to_period("M").astype(str)

    # Save order-grain master CSV (also cleanly loadable into MySQL 8.0)
    master_path = os.path.join(OUT_DIR, "olist_orders_master.csv")
    master.to_csv(master_path, index=False)

    # Print quick validation summary
    deliv = master[master["is_valid_delivered"] == 1]
    late_rate = deliv["is_late"].mean() * 100
    print("\n=== CLEAN ORDER-GRAIN SUMMARY ===")
    print(f"Master rows saved:       {len(master):,}")
    print(f"Valid delivered orders:  {len(deliv):,} ({len(deliv)/len(master)*100:.2f}%)")
    print(f"Overall SLA breach rate: {late_rate:.2f}% ({int(deliv['is_late'].sum()):,} late orders)")
    print(f"Median delivery time:    {deliv['delivery_days'].median():.2f} days")
    print(f"Median freight ratio:    {deliv['freight_to_price_ratio'].median()*100:.2f}%")
    print("\nSLA Attribution Breakdown (Valid Delivered):")
    print(deliv["sla_attribution"].value_counts().to_string())
    print("\nReview Score by Late Status:")
    print(
        deliv.groupby("is_late")["review_score"]
        .agg(["count", "mean", lambda s: (s == 1).mean() * 100])
        .rename(columns={"<lambda_0>": "one_star_pct"})
        .to_string()
    )


if __name__ == "__main__":
    main()
