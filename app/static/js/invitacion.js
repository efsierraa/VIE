// El servidor vuelve a validar; esto evita un viaje por un descuido de tecleo.
const formInvitacion = document.getElementById("invitacion-form");

if (formInvitacion) {
  formInvitacion.addEventListener("submit", evento => {
    const datos = new FormData(formInvitacion);
    if (datos.get("clave") !== datos.get("repetir")) {
      evento.preventDefault();
      alert("Las claves no coinciden");
    }
  });
}
