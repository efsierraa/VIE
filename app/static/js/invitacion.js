// El servidor vuelve a validar; esto evita un viaje por un descuido de tecleo.
const formInvitacion = document.getElementById("invitacion-form");

if (formInvitacion) {
  formInvitacion.addEventListener("submit", (evento) => {
    const datos = new FormData(formInvitacion);
    const clave = datos.get("clave");
    const repetir = datos.get("repetir");
    if (clave !== null && repetir !== null && clave !== repetir) {
      evento.preventDefault();
      alert(window.tSeguro("invitacion.error_no_coinciden"));
      const campo = formInvitacion.querySelector("input[name=repetir]");
      if (campo) campo.focus();
      return;
    }
    // Un doble clic gastaría el enlace en dos POST; el segundo daría error.
    const boton = formInvitacion.querySelector("button[type=submit]");
    if (boton) {
      boton.disabled = true;
      // Si el navegador no navega (red caída, validador externo), se recupera.
      setTimeout(() => {
        boton.disabled = false;
      }, 4000);
    }
  });
}
