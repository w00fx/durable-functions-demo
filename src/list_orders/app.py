import json
import os
from decimal import Decimal

import boto3

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ.get("ORDERS_TABLE", "orders"))


class DecimalEncoder(json.JSONEncoder):
    """JSON encoder that handles Decimal types from DynamoDB."""

    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)


def handler(event: dict, context) -> dict:
    """
    List all orders from DynamoDB.

    Returns orders sorted by creation date (newest first).
    """
    print(f"List orders handler received event: {json.dumps(event)}")

    try:
        # Scan all orders from DynamoDB
        response = table.scan()
        orders = response.get("Items", [])

        # Handle pagination if there are more items
        while "LastEvaluatedKey" in response:
            response = table.scan(ExclusiveStartKey=response["LastEvaluatedKey"])
            orders.extend(response.get("Items", []))

        # Sort by creation date (newest first)
        orders.sort(key=lambda x: x.get("createdAt", ""), reverse=True)

        return {
            "statusCode": 200,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
            },
            "body": json.dumps(
                {"orders": orders, "count": len(orders)}, cls=DecimalEncoder
            ),
        }

    except Exception as e:
        print(f"Error listing orders: {str(e)}")
        return {
            "statusCode": 500,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
            },
            "body": json.dumps({"error": f"Failed to list orders: {str(e)}"}),
        }
