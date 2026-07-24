import boto3

dynamodb = boto3.resource("dynamodb", region_name="ap-south-1")

table = dynamodb.Table("Users")

print("Connected successfully!")

print("Table Name:", table.table_name)