import json
import os
from datetime import datetime

import boto3

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ.get("ORDERS_TABLE", "orders"))
lambda_client = boto3.client("lambda")


def get_order(order_id: str) -> dict | None:
    """Get order from DynamoDB."""
    response = table.get_item(Key={"orderId": order_id})
    return response.get("Item")


def handler(event: dict, context) -> dict:
    """
    Handle approval/rejection callbacks for orders.

    This function receives approve/reject requests from the frontend
    and sends the callback to the durable function.
    """
    print(f"Callback handler received event: {json.dumps(event)}")

    # Get order ID from path parameters
    path_params = event.get("pathParameters", {})
    order_id = path_params.get("orderId")

    if not order_id:
        return {
            "statusCode": 400,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
            },
            "body": json.dumps({"error": "Order ID is required"}),
        }

    # Determine action from path
    path = event.get("path", "")
    is_approval = "/approve" in path

    # Get the order to retrieve callback ID
    order = get_order(order_id)
    if not order:
        return {
            "statusCode": 404,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
            },
            "body": json.dumps({"error": f"Order {order_id} not found"}),
        }

    callback_id = order.get("callbackId")
    if not callback_id:
        return {
            "statusCode": 400,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
            },
            "body": json.dumps(
                {"error": f"Order {order_id} is not awaiting approval"}
            ),
        }

    # Update order status immediately
    new_status = "approved" if is_approval else "rejected"
    table.update_item(
        Key={"orderId": order_id},
        UpdateExpression="SET #status = :status, updatedAt = :updatedAt",
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={
            ":status": new_status,
            ":updatedAt": datetime.utcnow().isoformat(),
        },
    )

    # Send callback to durable function
    try:
        if is_approval:
            lambda_client.send_durable_execution_callback_success(
                CallbackId=callback_id,
                Result=json.dumps({"approved": True, "approvedBy": "manager"}),
            )
            message = f"Order {order_id} approved successfully"
        else:
            lambda_client.send_durable_execution_callback_success(
                CallbackId=callback_id,
                Result=json.dumps({"approved": False, "rejectedBy": "manager"}),
            )
            message = f"Order {order_id} rejected"

        print(message)
        return {
            "statusCode": 200,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
            },
            "body": json.dumps(
                {
                    "success": True,
                    "orderId": order_id,
                    "action": "approved" if is_approval else "rejected",
                    "message": message,
                }
            ),
        }

    except lambda_client.exceptions.ResourceNotFoundException:
        return {
            "statusCode": 404,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
            },
            "body": json.dumps(
                {"error": "Durable execution not found or already completed"}
            ),
        }
    except Exception as e:
        print(f"Error sending callback: {str(e)}")
        return {
            "statusCode": 500,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
            },
            "body": json.dumps({"error": f"Failed to process callback: {str(e)}"}),
        }
