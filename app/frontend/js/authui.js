// Sign-in button and dialog shared by the control room and the patrol form.
import { t } from "./i18n.js";
import { esc } from "./util.js";
import { signIn, completeNewPassword, currentUser, signOut } from "./auth.js";

let dialog;

function ensureDialog() {
  if (dialog) return dialog;
  dialog = document.createElement("dialog");
  dialog.className = "auth-dialog";
  dialog.setAttribute("aria-labelledby", "auth-title");
  document.body.appendChild(dialog);
  return dialog;
}

/** Opens the sign-in dialog. Resolves true when signed in, false when cancelled. */
export function openSignIn() {
  const d = ensureDialog();
  let challenge = null;
  const render = (error = "") => {
    d.innerHTML = `
      <form method="dialog" class="auth-form" novalidate>
        <h2 id="auth-title">${esc(t("sign_in_title"))}</h2>
        ${
          challenge
            ? `<p>${esc(t("new_password_hint"))}</p>
               <label>${esc(t("new_password"))}<input name="newpw" type="password" autocomplete="new-password" required></label>`
            : `<label>${esc(t("username"))}<input name="user" autocomplete="username" required></label>
               <label>${esc(t("password"))}<input name="pw" type="password" autocomplete="current-password" required></label>`
        }
        <p class="form-error" role="alert">${esc(error)}</p>
        <div class="btn-row">
          <button type="submit" class="btn btn-primary" value="ok">${esc(t("sign_in"))}</button>
          <button type="button" class="btn" data-cancel>${esc(t("cancel"))}</button>
        </div>
      </form>`;
    d.querySelector("input")?.focus();
  };
  return new Promise((resolve) => {
    render();
    const onClose = () => {
      d.removeEventListener("close", onClose);
      resolve(!!currentUser());
    };
    d.addEventListener("close", onClose);
    d.onclick = (e) => {
      if (e.target.closest("[data-cancel]")) d.close();
    };
    d.onsubmit = async (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      try {
        if (challenge) {
          await completeNewPassword(challenge.username, String(f.get("newpw") || ""), challenge.session);
          d.close();
          return;
        }
        const r = await signIn(String(f.get("user") || "").trim(), String(f.get("pw") || ""));
        if (r.challenge) {
          challenge = r;
          render();
          return;
        }
        d.close();
      } catch (err) {
        render(err.message || String(err));
      }
    };
    d.showModal();
  });
}

/** Renders the sign-in / sign-out control into a container. */
export function renderAuthArea(container, { demo, onChange }) {
  if (!container) return;
  if (demo) {
    container.innerHTML = `<span class="small muted">${esc(t("demo_no_auth"))}</span>`;
    return;
  }
  const user = currentUser();
  container.innerHTML = user
    ? `<span class="small">${esc(t("signed_in_as", { who: user }))}</span>
       <button type="button" class="btn btn-small" data-signout>${esc(t("sign_out"))}</button>`
    : `<button type="button" class="btn btn-small btn-primary" data-signin>${esc(t("sign_in"))}</button>`;
  container.querySelector("[data-signin]")?.addEventListener("click", async () => {
    await openSignIn();
    renderAuthArea(container, { demo, onChange });
    onChange?.();
  });
  container.querySelector("[data-signout]")?.addEventListener("click", () => {
    signOut();
    renderAuthArea(container, { demo, onChange });
    onChange?.();
  });
}
