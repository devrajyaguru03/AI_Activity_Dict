import { useState, type FormEvent } from "react";
import { Eye, EyeOff, ScanLine } from "lucide-react";
import { api, type User } from "../api";

function Password({
  confirm = false,
  signup,
  error,
}: {
  confirm?: boolean;
  signup: boolean;
  error?: string;
}) {
  const [show, toggle] = useState(false);
  const title = confirm ? "Confirm Password" : "Password";
  return (
    <>
      <label htmlFor={title.replace(" ", "-")}>{title}</label>
      <div className="relative">
        <input
          id={title.replace(" ", "-")}
          name={confirm ? "confirm_password" : "password"}
          autoComplete={signup ? "new-password" : "current-password"}
          type={show ? "text" : "password"}
          className="pr-12"
          required
        />
        <button
          type="button"
          className="absolute right-1 top-1 border-none"
          aria-label={(show ? "Hide " : "Show ") + title}
          onClick={() => toggle(!show)}
        >
          {show ? <EyeOff /> : <Eye />}
        </button>
      </div>
      {signup && !confirm && (
        <p className="text-xs leading-5 text-slate-500 mt-1">
          Use 8–128 characters with uppercase and lowercase letters, a number
          and a special character.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
    </>
  );
}

export default function AuthForm({
  onSuccess,
}: {
  onSuccess: (user: User) => void;
}) {
  const [signup, setSignup] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const form = new FormData(e.currentTarget);
    const email = String(form.get("email")).trim().toLowerCase();
    const password = String(form.get("password"));
    const company_name = String(form.get("company_name") ?? "").trim();
    const confirm_password = String(form.get("confirm_password") ?? "");
    const issues: Record<string, string> = {};
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) || email.length > 254)
      issues.email = "Enter a valid email address.";
    if (!password) issues.password = "Enter your password.";
    if (signup) {
      if (company_name.length < 2 || company_name.length > 100)
        issues.company = "Enter a company name with 2 to 100 characters.";
      if (
        password.length < 8 ||
        password.length > 128 ||
        ![/[A-Z]/, /[a-z]/, /[0-9]/, /[^a-zA-Z0-9\s]/].every((rule) =>
          rule.test(password),
        )
      )
        issues.password = "Password does not meet the requirements.";
      if (password !== confirm_password)
        issues.confirm = "Passwords do not match.";
    }
    setErrors(issues);
    if (Object.keys(issues).length) return;
    setBusy(true);
    try {
      const user = await api<User>(
        signup ? "/auth/signup" : "/auth/login",
        "POST",
        signup
          ? { email, password, company_name, confirm_password }
          : { email, password },
      );
      onSuccess(user);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Request failed";
      setErrors({
        [message.includes("email") && !message.includes("or password")
          ? "email"
          : "form"]: message,
      });
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="min-h-screen grid place-items-center p-5">
      <section className="w-full max-w-md">
        <h1 className="flex items-center justify-center gap-3 text-xl font-bold mb-6">
          <span className="p-2 bg-blue-600 rounded-xl text-white">
            <ScanLine />
          </span>
          AI Activity Detection
        </h1>
        <form
          key={String(signup)}
          className="panel p-7 sm:p-9"
          noValidate
          onSubmit={submit}
        >
          <h2>{signup ? "Create Your Account" : "Welcome Back"}</h2>
          <fieldset disabled={busy}>
            {signup && (
              <>
                <label>
                  Company Name
                  <input
                    name="company_name"
                    autoComplete="organization"
                    required
                  />
                </label>
                {errors.company && <p role="alert">{errors.company}</p>}
              </>
            )}
            <label>
              Email Address
              <input
                name="email"
                type="email"
                autoComplete="username"
                required
              />
            </label>
            {errors.email && <p role="alert">{errors.email}</p>}
            <Password signup={signup} error={errors.password} />
            {signup && <Password signup confirm error={errors.confirm} />}
            {errors.form && <p role="alert">{errors.form}</p>}
            <button className="primary w-full mt-6">
              {busy ? "Please wait…" : signup ? "Sign Up" : "Sign In"}
            </button>
            <div className="flex flex-wrap items-center justify-center mt-4 text-slate-600">
              {signup ? "Already have an account?" : "Don’t have an account?"}
              <button
                type="button"
                className="text-blue-700 border-none"
                onClick={() => {
                  setErrors({});
                  setSignup(!signup);
                }}
              >
                {signup ? "Sign In" : "Sign Up"}
              </button>
            </div>
          </fieldset>
        </form>
      </section>
    </main>
  );
}
