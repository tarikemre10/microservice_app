// User with access only to the Order History database. Mongo runs this only on first start (empty
// volume).
db = db.getSiblingDB("order_history");
db.createUser({
  user: "order_history",
  pwd: process.env.ORDER_HISTORY_DB_PASSWORD,
  roles: [{ role: "readWrite", db: "order_history" }],
});
