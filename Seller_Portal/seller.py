
@app.route("/api/seller/products/<int:product_id>", methods=["PUT", "DELETE"])
@seller_required
def manage_product(product_id):
    seller_id = get_seller_id()
    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT *
            FROM products
            WHERE id = %s AND seller_id = %s
        """, (product_id, seller_id))

        product = cursor.fetchone()

        if not product:
            return jsonify({"error": "Product not found."}), 404

        if request.method == "DELETE":
            cursor.execute("""
                DELETE FROM products
                WHERE id = %s AND seller_id = %s
            """, (product_id, seller_id))

            connection.commit()

            return jsonify({
                "message": "Product deleted successfully."
            })

        name = str(
            request_value("name", product["name"])
        ).strip()

        price = float(
            request_value("price", product["price"])
        )

        quantity = float(
            request_value("quantity", product["quantity"])
        )

        quantity_unit = str(
            request_value(
                "quantity_unit",
                product["quantity_unit"] or "kg"
            )
        ).strip().lower()

        if not name or price < 0 or quantity < 0:
            raise ValueError("Enter valid product details.")

        if quantity_unit not in ("kg", "grams"):
            raise ValueError("Select kg or grams.")

        uploaded_file = request.files.get("image")
        image_data, image_mime_type = read_product_image(uploaded_file)

        cursor.execute("""
            UPDATE products
            SET name = %s,
                description = %s,
                category = %s,
                price = %s,
                quantity = %s,
                quantity_unit = %s,
                image_data = COALESCE(%s, image_data),
                image_mime_type = COALESCE(%s, image_mime_type),
                updated_at = CURRENT_TIMESTAMP
            WHERE id = %s AND seller_id = %s
        """, (
            name,
            request_value(
                "description",
                product["description"] or ""
            ),
            request_value(
                "category",
                product["category"] or ""
            ),
            price,
            quantity,
            quantity_unit,
            image_data,
            image_mime_type,
            product_id,
            seller_id
        ))

        connection.commit()

        return jsonify({
            "message": "Product updated successfully."
        })

    except (ValueError, TypeError) as error:
        connection.rollback()
        return jsonify({"error": str(error)}), 400

    except MySQLError as error:
        connection.rollback()
        print("Manage product error:", error)
        return jsonify({"error": "Unable to manage product."}), 500

    finally:
        cursor.close()
        connection.close()
