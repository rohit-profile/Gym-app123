(() => {
  "use strict";
  // Cash needs no reference; other methods should carry the bank/UPI transaction ID.
  const method = document.getElementById("id_method");
  const reference = document.getElementById("id_transaction_id");
  if (!method || !reference) return;
  const update = () => { reference.placeholder = method.value === "cash" ? "Not needed for cash" : "UPI / card / bank reference"; };
  method.addEventListener("change", update);
  update();
})();
