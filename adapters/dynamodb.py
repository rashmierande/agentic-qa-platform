"""DynamoDB adapter for dedup state storage."""
import time
from typing import Optional
import boto3
from .base import StateStoreAdapter


class DynamoDBAdapter(StateStoreAdapter):
    def __init__(self, table_name: str, region: str = "us-east-2"):
        self.table = boto3.resource("dynamodb", region_name=region).Table(table_name)

    def get(self, key: str) -> Optional[dict]:
        resp = self.table.get_item(Key={"dedup_key": key})
        return resp.get("Item")

    def put(self, key: str, data: dict, ttl_days: int = 30) -> None:
        item = {"dedup_key": key, **data}
        if ttl_days:
            item["expires_at"] = int(time.time()) + (ttl_days * 86400)
        self.table.put_item(Item=item)

    def update(self, key: str, data: dict) -> None:
        update_expr = "SET " + ", ".join(f"#{k} = :{k}" for k in data)
        expr_names = {f"#{k}": k for k in data}
        expr_values = {f":{k}": v for k, v in data.items()}
        self.table.update_item(
            Key={"dedup_key": key},
            UpdateExpression=update_expr,
            ExpressionAttributeNames=expr_names,
            ExpressionAttributeValues=expr_values,
        )
