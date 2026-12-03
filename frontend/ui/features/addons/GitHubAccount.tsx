"use client";

import { copyText } from "@/ui/client/browser";
import { useCancelGitHubSignIn, useGitHubAccount, useStartGitHubSignIn } from "@/ui/client/connectors";
import type { GitHubAccount as Account } from "@/ui/client/contracts.generated";
import { Button } from "@/ui/primitives/Button";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { TextLink } from "@/ui/primitives/TextLink";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";

function Command({ text }: { text: string }) {
  return <code className="rounded-sm bg-surface-sunken px-1 font-mono text-sm text-ink-primary">{text}</code>;
}

/** gh's one-time code while the person signs in through the company's SSO in their browser. */
function Waiting({ code, url }: { code: string; url: string }) {
  const toast = useToast();
  const cancel = useCancelGitHubSignIn();
  return (
    <div className="flex flex-col items-start gap-3">
      <p className="text-md text-ink-secondary">{t("addons.github.signIn.steps")}</p>
      <p data-testid="github-code" className="rounded-md bg-surface-sunken px-4 py-2 font-mono text-xl tabular-nums text-ink-primary">{code}</p>
      <div className="flex flex-wrap items-center gap-3">
        <TextLink href={url} target="_blank" rel="noreferrer">{t("addons.github.signIn.open")}</TextLink>
        <Button onClick={() => void copyText(code).then(() => toast({ title: t("addons.github.signIn.copied") }))}>{t("addons.github.signIn.copy")}</Button>
        <Button variant="quiet" loading={cancel.isPending} onClick={() => cancel.mutate()}>{t("addons.github.signIn.cancel")}</Button>
      </div>
      <p role="status" className="flex items-center gap-2 text-md text-ink-muted"><StatusDot tone="waiting" />{t("addons.github.signIn.waiting")}</p>
    </div>
  );
}

function Headline({ account }: { account: Account }) {
  const { host, login } = account;
  const [tone, text] =
    account.state === "signed_in" ? (["done", login ? t("addons.github.signedInAs", { login, host }) : t("addons.github.signedIn", { host })] as const)
    : account.state === "signed_out" ? (["waiting", t("addons.github.signedOut", { host })] as const)
    : account.state === "no_gh" ? (["failed", t("addons.github.noGh")] as const)
    : account.state === "unreachable" ? (["failed", t("addons.github.unreachable", { host })] as const)
    : (["failed", t("addons.github.error")] as const);
  return <p className="flex items-center gap-2 text-md font-medium text-ink-primary"><StatusDot tone={tone} />{text}</p>;
}

/** GitHub's own part of its page: is gh there, which server, who is signed in, and the button to
 *  sign in. Connect is offered only once this says signed in (2026-12-03). */
export function GitHubAccountPanel() {
  const account = useGitHubAccount();
  const start = useStartGitHubSignIn();
  if (account.isPending) return <Skeleton className="h-24 w-full" />;
  if (!account.data) return <ErrorState title={t("addons.github.error")} onRetry={() => void account.refetch()} />;
  const data = account.data;
  const signIn = data.sign_in ?? { state: "idle" as const };
  const waiting = signIn.state === "waiting" && signIn.user_code && signIn.verification_url;
  const signInNow = () =>
    start.mutate(undefined, {
      // Opens the page where the code goes; the link stays on the page in case it's blocked.
      onSuccess: (next) => {
        if (next.sign_in?.verification_url) window.open(next.sign_in.verification_url, "_blank", "noopener,noreferrer");
      },
    });
  return (
    <section aria-label={t("addons.github.account")} data-testid="github-account" className="flex flex-col gap-3 rounded-lg border border-line-subtle bg-surface-raised p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Headline account={data} />
        {!waiting ? <Button variant="quiet" loading={account.isFetching && !start.isPending} onClick={() => void account.refetch()}>{t("addons.github.checkAgain")}</Button> : null}
      </div>
      {!data.host_set ? <p className="text-sm text-status-warning">{t("addons.github.noServer")}</p> : null}
      {data.state === "no_gh" ? (
        <p className="text-sm text-ink-secondary">
          {t("addons.github.install")} <Command text={data.install ?? ""} />{" "}
          <TextLink href="https://cli.github.com" target="_blank" rel="noreferrer">{t("addons.github.installLink")}</TextLink>
        </p>
      ) : data.detail && data.state !== "signed_out" ? <p className="text-sm text-ink-secondary">{data.detail}</p> : null}
      {waiting ? (
        <Waiting code={signIn.user_code ?? ""} url={signIn.verification_url ?? ""} />
      ) : data.state === "signed_out" ? (
        <div className="flex flex-col items-start gap-2">
          {data.detail && data.login ? <p className="text-sm text-ink-secondary">{data.detail}</p> : null}
          <Button variant="primary" loading={start.isPending} onClick={signInNow}>{t("addons.github.signIn")}</Button>
          <p className="text-sm text-ink-muted">{t("addons.github.signIn.how")}</p>
          <p className="text-sm text-ink-muted">{t("addons.github.signIn.terminal")} <Command text={data.sign_in_command ?? ""} /></p>
        </div>
      ) : null}
      {signIn.state === "failed" && !waiting ? <ErrorState title={t("addons.github.signIn.failed")} {...(signIn.error ? { description: signIn.error } : {})} /> : null}
    </section>
  );
}
