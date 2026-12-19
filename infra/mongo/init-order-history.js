// Order History servisi için yalnızca kendi veritabanına yetkili kullanıcı.
// Mongo yalnızca ilk açılışta (boş volume) çalıştırır.
db = db.getSiblingDB("order_history");
db.createUser({
  user: "order_history",
  pwd: process.env.ORDER_HISTORY_DB_PASSWORD,
  roles: [{ role: "readWrite", db: "order_history" }],
});
