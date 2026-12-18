import json
import os


PATTERNS = """
MATCH (ip:IPAddress)<-[:FROM_IP]-(event:AuthEvent)-[:FOR_USER]->(user:User)
WHERE event.batch = $batch AND event.outcome = 'failure'
MATCH (event)-[:ON_DEVICE]->(device:Device)
WITH ip, collect(DISTINCT user.id) AS users, collect(DISTINCT device.id) AS devices,
     count(DISTINCT event) AS failures
WHERE size(users) >= $min_users
RETURN ip.address AS source_ip, users, devices, failures
ORDER BY failures DESC, source_ip
LIMIT 50
"""

WRITE_EVENTS = """
UNWIND $rows AS row
MERGE (u:User {id: row.user_id})
MERGE (ip:IPAddress {address: row.source_ip})
MERGE (d:Device {id: row.device_id})
MERGE (e:AuthEvent {id: row.id})
SET e.batch = $batch, e.timestamp = datetime(row.timestamp), e.outcome = row.outcome
MERGE (e)-[:FOR_USER]->(u)
MERGE (e)-[:FROM_IP]->(ip)
MERGE (e)-[:ON_DEVICE]->(d)
"""


def driver():
    from neo4j import GraphDatabase

    return GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ.get("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"]),
        connection_timeout=5,
    )


def load_batch(folder):
    with (folder / "events.jsonl").open(encoding="utf-8") as stream:
        events = (json.loads(line) for line in stream)
        rows = [
            {**event, "id": f"{folder.name}:{event['event_id']}"}
            for event in events if event["kind"] == "auth"
        ]
    with driver() as connection:
        for label, prop in (("AuthEvent", "id"), ("User", "id"), ("IPAddress", "address"), ("Device", "id")):
            connection.execute_query(
                f"CREATE CONSTRAINT IF NOT EXISTS FOR (node:{label}) REQUIRE node.{prop} IS UNIQUE",
                database_="neo4j",
            )
        for index in range(0, len(rows), 500):
            connection.execute_query(
                WRITE_EVENTS, rows=rows[index:index + 500], batch=folder.name, database_="neo4j"
            )
    return {"auth_events": len(rows)}


def suspicious_relationships(batch):
    with driver() as connection:
        records, _, _ = connection.execute_query(
            PATTERNS, batch=batch, min_users=3, database_="neo4j", routing_="r"
        )
        return [record.data() for record in records]

