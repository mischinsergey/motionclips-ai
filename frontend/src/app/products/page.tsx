"use client";

import { Check, Loader2, Plus, ShieldAlert, ShieldCheck, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { AdCycle } from "@/components/ad-cycle";
import { ProductAdsPanel } from "@/components/product-ads-panel";
import { AppShell } from "@/components/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/client";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { ClaimDigest, Product, ProductAttribute } from "@/lib/types";

const STATUS_TONE: Record<string, "positive" | "accent" | "danger" | "neutral"> = {
  confirmed: "positive",
  user_confirmed: "accent",
  unsupported: "neutral",
  rejected: "danger",
};

export default function ProductsPage() {
  const { t } = useI18n();
  const { workspace } = useAuth();
  const [products, setProducts] = useState<Product[]>([]);
  const [selected, setSelected] = useState<Product | null>(null);
  const [facts, setFacts] = useState<ProductAttribute[]>([]);
  const [claims, setClaims] = useState<ClaimDigest | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const loadProducts = useCallback(async () => {
    if (!workspace) return;
    try {
      const rows = await api.products.list(workspace.id);
      setProducts(rows);
      if (rows.length > 0) setSelected((current) => current ?? rows[0]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    }
  }, [workspace, t]);

  const loadDetails = useCallback(async (product: Product) => {
    try {
      const [attributes, digest] = await Promise.all([
        api.products.facts(product.id),
        api.products.claims(product.id),
      ]);
      setFacts(attributes);
      setClaims(digest);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    }
  }, [t]);

  useEffect(() => {
    void loadProducts();
  }, [loadProducts]);

  useEffect(() => {
    if (selected) void loadDetails(selected);
  }, [selected, loadDetails]);

  async function createProduct() {
    if (!workspace || !name.trim()) return;
    setBusy("create");
    try {
      const product = await api.products.create(workspace.id, {
        name: name.trim(),
        description,
      });
      setName("");
      setDescription("");
      await loadProducts();
      setSelected(product);
      await api.products.extractFacts(product.id);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setBusy(null);
    }
  }

  async function confirmClaim(claimId: string, status: string) {
    if (!selected) return;
    setBusy(claimId);
    try {
      await api.products.confirm(selected.id, claimId, { status });
      await loadDetails(selected);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setBusy(null);
    }
  }

  return (
    <AppShell>
      <div className="mb-8">
        <h1 className="text-2xl font-semibold tracking-tight">{t("products.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("products.subtitle")}</p>
      </div>

      {error && (
        <div className="mb-6 rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.4fr)]">
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>{t("products.new")}</CardTitle>
            </CardHeader>
            <div className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="product-name">{t("products.name")}</Label>
                <Input
                  id="product-name"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="Aurora Speaker"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="product-description">{t("products.description")}</Label>
                <Textarea
                  id="product-description"
                  rows={4}
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                  placeholder="Material: anodized aluminium. It keeps playing for 30 hours."
                />
              </div>
              <Button
                className="w-full"
                disabled={busy === "create" || !name.trim()}
                onClick={() => void createProduct()}
              >
                {busy === "create" ? (
                  <Loader2 size={15} className="animate-spin" />
                ) : (
                  <Plus size={15} />
                )}
                {t("products.create")}
              </Button>
            </div>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("products.list")}</CardTitle>
              <CardDescription>{products.length}</CardDescription>
            </CardHeader>
            <ul className="space-y-1">
              {products.map((product) => (
                <li key={product.id}>
                  <button
                    type="button"
                    onClick={() => setSelected(product)}
                    className={cn(
                      "w-full rounded-lg px-3 py-2 text-left text-sm transition-colors",
                      selected?.id === product.id
                        ? "bg-elevated text-ink"
                        : "text-muted hover:bg-elevated/60 hover:text-ink",
                    )}
                  >
                    {product.name}
                  </button>
                </li>
              ))}
              {products.length === 0 && (
                <li className="py-3 text-center text-sm text-muted">{t("products.empty")}</li>
              )}
            </ul>
          </Card>
        </div>

        <div className="space-y-4">
          {!selected ? (
            <Card>
              <p className="py-6 text-center text-sm text-muted">{t("products.select")}</p>
            </Card>
          ) : (
            <>
              <AdCycle
                productId={selected.id}
                usableClaims={claims?.summary.usable ?? 0}
              />

              <Card>
                <CardHeader>
                  <div>
                    <CardTitle>{selected.name}</CardTitle>
                    <CardDescription>{selected.description || t("products.noDescription")}</CardDescription>
                  </div>
                  <Badge tone="outline">{selected.language.toUpperCase()}</Badge>
                </CardHeader>

                <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">
                  {t("products.facts")} · {facts.length}
                </p>
                <ul className="space-y-1 text-sm">
                  {facts.map((fact) => (
                    <li key={fact.id} className="flex items-center justify-between gap-3 py-1">
                      <span className="text-ink">
                        {fact.attribute_name}
                        <span className="text-muted"> — {fact.attribute_value}</span>
                      </span>
                      <Badge tone="neutral">{fact.status}</Badge>
                    </li>
                  ))}
                  {facts.length === 0 && (
                    <li className="text-sm text-muted">{t("products.noFacts")}</li>
                  )}
                </ul>
              </Card>

              <Card>
                <CardHeader>
                  <div>
                    <CardTitle>{t("products.claims")}</CardTitle>
                    <CardDescription>
                      {claims
                        ? `${t("products.usable")}: ${claims.summary.usable} · ${t("products.blocked")}: ${claims.summary.blocked}`
                        : t("common.loading")}
                    </CardDescription>
                  </div>
                  {claims && claims.summary.usable > 0 ? (
                    <ShieldCheck size={18} className="text-positive" />
                  ) : (
                    <ShieldAlert size={18} className="text-accent" />
                  )}
                </CardHeader>

                <ul className="space-y-2">
                  {(claims?.claims ?? []).map((claim) => (
                    <li
                      key={claim.id}
                      className="rounded-lg border border-line/70 bg-elevated/40 px-3 py-2"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone={STATUS_TONE[claim.status] ?? "neutral"}>{claim.status}</Badge>
                        <span className="text-sm text-ink">{claim.claim_text}</span>
                      </div>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {claim.status === "unsupported" && (
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={busy === claim.id}
                            onClick={() => void confirmClaim(claim.id, "user_confirmed")}
                          >
                            <Check size={13} />
                            {t("products.confirm")}
                          </Button>
                        )}
                        {claim.status === "user_confirmed" && (
                          <Button
                            size="sm"
                            disabled={busy === claim.id}
                            onClick={() => void confirmClaim(claim.id, "confirmed")}
                          >
                            <ShieldCheck size={13} />
                            {t("products.markVerified")}
                          </Button>
                        )}
                        {claim.status !== "rejected" && (
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={busy === claim.id}
                            onClick={() => void confirmClaim(claim.id, "rejected")}
                          >
                            <X size={13} />
                            {t("products.reject")}
                          </Button>
                        )}
                      </div>
                    </li>
                  ))}
                  {claims && claims.claims.length === 0 && (
                    <li className="py-2 text-sm text-muted">{t("products.noClaims")}</li>
                  )}
                </ul>
                <p className="mt-3 text-[11px] text-muted/70">{t("products.guardHint")}</p>
              </Card>
            </>
          )}
        </div>
      </div>
    </AppShell>
  );
}
