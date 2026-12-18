from delta import configure_spark_with_delta_pip
from pyspark.sql import SparkSession, functions as F


def spark_session():
    builder = (
        SparkSession.builder.appName("Sentinel")
        .master("local[2]")
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
    )
    return configure_spark_with_delta_pip(builder).getOrCreate()


def transform(spark, source):
    schema = (
        "event_id STRING, timestamp STRING, user_id STRING, device_id STRING, "
        "source_ip STRING, kind STRING, outcome STRING, bytes_out LONG, label INT"
    )
    rows = spark.read.schema(schema).option("mode", "FAILFAST").json(str(source))
    has_offset = F.col("timestamp").rlike(r"(Z|[+-][0-9]{2}:[0-9]{2})$")
    rows = rows.withColumn("timestamp", F.when(has_offset, F.try_to_timestamp("timestamp")))
    valid_identity = F.lit(True)
    for field in ("event_id", "user_id", "device_id"):
        valid_identity = valid_identity & F.length(F.trim(field)).between(1, 100)
    ip = F.split("source_ip", r"\.")
    valid_ip = F.col("source_ip").rlike(r"^(0|[1-9][0-9]{0,2})(\.(0|[1-9][0-9]{0,2})){3}$")
    valid_ip = valid_ip & F.forall(ip, lambda part: part.try_cast("int").between(0, 255))
    valid_outcome = (
        ((F.col("kind") == "auth") & F.col("outcome").isin("success", "failure"))
        | ((F.col("kind") == "network") & F.col("outcome").isin("allowed", "blocked"))
    )
    valid = (
        valid_identity & valid_ip & valid_outcome & F.col("timestamp").isNotNull()
        & F.col("bytes_out").between(0, 10**12) & F.col("label").isin(0, 1)
    )
    if rows.where(~F.coalesce(valid, F.lit(False))).take(1):
        raise ValueError("Invalid security log row")
    unique = rows.distinct()
    if unique.groupBy("event_id").count().where("count > 1").take(1):
        raise ValueError("Conflicting rows share an event ID")
    return (
        unique.withColumn("auth_failure", (F.col("outcome") == "failure").cast("int"))
        .withColumn("network_blocked", (F.col("outcome") == "blocked").cast("int"))
        .withColumn("hour_utc", F.hour("timestamp"))
    )

