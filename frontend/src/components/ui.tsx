"use client";

/**
 * Shared UI building blocks, rendered with the Astryx design system (Meta, beta).
 * Pages use these wrappers so the look stays consistent and Astryx can be swapped in one place.
 */
import Link from "next/link";
import { useState } from "react";
import { AlertDialog } from "@astryxdesign/core/AlertDialog";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button as AxButton } from "@astryxdesign/core/Button";
import { Card as AxCard } from "@astryxdesign/core/Card";
import { HStack } from "@astryxdesign/core/HStack";
import { Heading } from "@astryxdesign/core/Heading";
import { Spinner } from "@astryxdesign/core/Spinner";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import type { RubricStatus } from "@/lib/types";
import { RUBRIC_STATUS_LABEL } from "@/lib/types";

/** Native form controls (inputs, selects, textareas) styled to sit next to Astryx components. */
export const inputClass =
  "w-full rounded-md border border-border bg-surface px-2 py-1.5 text-sm outline-none focus:border-accent focus:ring-2 focus:ring-accent/20 disabled:cursor-not-allowed disabled:opacity-70";
export const fileInputClass =
  "text-sm file:mr-3 file:cursor-pointer file:rounded-md file:border file:border-border file:bg-surface file:px-3 file:py-1.5 file:text-sm file:font-medium hover:file:bg-background";

export function Card({ title, children, actions }: { title?: string; children: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <AxCard elevation="low">
      <VStack gap={3}>
        {title || actions ? (
          <HStack gap={2} vAlign="center" justify="between" wrap="wrap">
            {title ? <Heading level={2}>{title}</Heading> : <span />}
            {actions}
          </HStack>
        ) : null}
        {children}
      </VStack>
    </AxCard>
  );
}

type ButtonVariant = "primary" | "secondary" | "ghost" | "destructive";

export function Button({
  children,
  variant = "primary",
  onClick,
  disabled,
  loading,
  title,
  size = "md",
}: {
  children: string;
  variant?: ButtonVariant;
  onClick?: () => void;
  disabled?: boolean;
  loading?: boolean;
  title?: string;
  size?: "sm" | "md";
}) {
  return (
    <AxButton
      label={children}
      variant={variant}
      size={size}
      onClick={onClick}
      isDisabled={disabled}
      isLoading={loading}
      tooltip={title || undefined}
    />
  );
}

/**
 * A button that asks for confirmation first. Use it for actions that cannot be undone
 * (locking a rubric) or that spend Gemini quota (re-analysing a JD, screening CVs).
 */
export function ConfirmButton({
  children,
  confirmTitle,
  confirmText,
  confirmLabel,
  onConfirm,
  variant = "primary",
  actionVariant = "primary",
  disabled,
  loading,
  title,
  size,
}: {
  children: string;
  confirmTitle: string;
  confirmText: string;
  confirmLabel: string;
  onConfirm: () => unknown;
  variant?: ButtonVariant;
  actionVariant?: ButtonVariant;
  disabled?: boolean;
  loading?: boolean;
  title?: string;
  size?: "sm" | "md";
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button variant={variant} size={size} onClick={() => setOpen(true)} disabled={disabled} loading={loading} title={title}>
        {children}
      </Button>
      <AlertDialog
        isOpen={open}
        onOpenChange={setOpen}
        title={confirmTitle}
        description={confirmText}
        actionLabel={confirmLabel}
        cancelLabel="Hủy"
        actionVariant={actionVariant}
        onAction={() => {
          setOpen(false);
          onConfirm();
        }}
      />
    </>
  );
}

const STATUS_BADGE: Record<RubricStatus, "neutral" | "warning" | "success"> = {
  draft: "neutral",
  hr_reviewed: "warning",
  approved_locked: "success",
};

export function StatusBadge({ status }: { status: RubricStatus }) {
  return <Badge variant={STATUS_BADGE[status]} label={RUBRIC_STATUS_LABEL[status]} />;
}

export function ErrorText({ message }: { message: string | null | undefined }) {
  return message ? <Banner status="error" title="Có lỗi xảy ra" description={message} collapsible={false} /> : null;
}

export function Loading({ label = "Đang tải dữ liệu…" }: { label?: string }) {
  return (
    <div className="flex justify-center py-16">
      <Spinner size="lg" label={label} />
    </div>
  );
}

/** Page title block: optional back link, title, status badge and a short supporting line. */
export function PageHeader({
  back,
  title,
  badge,
  subtitle,
  mono,
}: {
  back?: { href: string; label: string };
  title: string;
  badge?: React.ReactNode;
  subtitle?: React.ReactNode;
  mono?: boolean;
}) {
  return (
    <VStack gap={1}>
      {back ? (
        <Link href={back.href} className="w-fit text-sm text-muted hover:text-foreground hover:underline">
          ← {back.label}
        </Link>
      ) : null}
      <HStack gap={3} vAlign="center" wrap="wrap">
        <span className="brand-dash" aria-hidden />
        <Heading level={1}>{mono ? <span className="font-mono">{title}</span> : <span className="text-navy">{title}</span>}</Heading>
        {badge}
      </HStack>
      {subtitle ? (
        <Text type="supporting" as="div">
          {subtitle}
        </Text>
      ) : null}
    </VStack>
  );
}

/** Small muted helper paragraph. */
export function Hint({ children }: { children: React.ReactNode }) {
  return (
    <Text type="supporting" size="sm" as="p">
      {children}
    </Text>
  );
}
