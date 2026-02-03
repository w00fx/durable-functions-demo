import json
import os
import uuid
from datetime import datetime
from decimal import Decimal

import boto3
from aws_durable_execution_sdk_python import (
    DurableContext,
    durable_execution,
    durable_step,
    StepContext,
)
from aws_durable_execution_sdk_python.config import CallbackConfig, Duration

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ.get("ORDERS_TABLE", "orders"))


@durable_step
def create_order(step_context: StepContext, event: dict) -> dict:
    """Create a new order in DynamoDB."""
    body = json.loads(event.get("body", "{}"))

    order_id = str(uuid.uuid4())
    order = {
        "orderId": order_id,
        "customerName": body.get("customerName", "Unknown"),
        "productName": body.get("productName", "Unknown Product"),
        "quantity": body.get("quantity", 1),
        "price": Decimal(str(body.get("price", 0))),
        "status": "pending_approval",
        "createdAt": datetime.utcnow().isoformat(),
        "updatedAt": datetime.utcnow().isoformat(),
    }

    table.put_item(Item=order)
    print(f"Order created: {order_id}")
    return order


@durable_step
def validate_order(step_context: StepContext, order: dict) -> dict:
    """Validate order details."""
    errors = []

    if not order.get("customerName"):
        errors.append("Customer name is required")
    if order.get("quantity", 0) <= 0:
        errors.append("Quantity must be greater than 0")
    if order.get("price", 0) < 0:
        errors.append("Price cannot be negative")

    if errors:
        raise ValueError(f"Validation failed: {', '.join(errors)}")

    print(f"Order {order['orderId']} validated successfully")
    return {"valid": True, "orderId": order["orderId"]}


@durable_step
def process_order(step_context: StepContext, order: dict) -> dict:
    """Process an approved order."""
    table.update_item(
        Key={"orderId": order["orderId"]},
        UpdateExpression="SET #status = :status, updatedAt = :updatedAt",
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={
            ":status": "processed",
            ":updatedAt": datetime.utcnow().isoformat(),
        },
    )
    print(f"Order {order['orderId']} processed successfully")
    return {"processed": True, "orderId": order["orderId"]}


@durable_step
def cancel_order(step_context: StepContext, order: dict) -> dict:
    """Cancel a rejected order."""
    table.update_item(
        Key={"orderId": order["orderId"]},
        UpdateExpression="SET #status = :status, updatedAt = :updatedAt",
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={
            ":status": "cancelled",
            ":updatedAt": datetime.utcnow().isoformat(),
        },
    )
    print(f"Order {order['orderId']} cancelled")
    return {"cancelled": True, "orderId": order["orderId"]}


@durable_step
def send_notification(step_context: StepContext, order: dict, approved: bool) -> dict:
    """Send notification about order status."""
    status = "approved and processed" if approved else "rejected and cancelled"
    message = f"Order {order['orderId']} for {order['customerName']} has been {status}"
    print(f"Notification sent: {message}")
    return {"notified": True, "message": message}


@durable_execution
def handler(event: dict, context: DurableContext) -> dict:
    """
    Order Approval Workflow using AWS Lambda Durable Functions.
    """
    print(f"Starting order workflow with event: {json.dumps(event)}")

    # Step 1: Create order in DynamoDB
    order = context.step(create_order(event))

    # Step 2: Validate order details
    context.step(validate_order(order))

    # Step 3: Create callback for approval
    callback = context.create_callback(
        name="approval_callback",
        config=CallbackConfig(timeout=Duration.from_minutes(5)),
    )

    # Store callback_id in DynamoDB so the approval handler can find it
    table.update_item(
        Key={"orderId": order["orderId"]},
        UpdateExpression="SET #status = :status, callbackId = :callbackId, updatedAt = :updatedAt",
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={
            ":status": "awaiting_approval",
            ":callbackId": callback.callback_id,
            ":updatedAt": datetime.utcnow().isoformat(),
        },
    )
    print(f"Order {order['orderId']} waiting for approval. Callback ID: {callback.callback_id}")

    # Wait for manager approval - execution suspends here
    approval_result = callback.result()

    # Parse JSON string result from callback
    if isinstance(approval_result, str):
        approval_result = json.loads(approval_result)

    approved = approval_result.get("approved", False) if approval_result else False
    print(f"Received approval decision: {approved}")

    # Step 4: Process or cancel based on approval
    if approved:
        context.step(process_order(order))
    else:
        context.step(cancel_order(order))

    # Step 5: Send notification
    context.step(send_notification(order, approved))

    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(
            {
                "orderId": order["orderId"],
                "status": "processed" if approved else "cancelled",
                "message": f"Order has been {'approved and processed' if approved else 'rejected and cancelled'}",
            }
        ),
    }
