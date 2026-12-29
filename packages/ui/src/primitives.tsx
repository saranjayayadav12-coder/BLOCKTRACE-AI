import type {
  ButtonHTMLAttributes,
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";
import { cn } from "./lib/cn";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary:
    "bg-[var(--bt-accent-primary)] text-[var(--bt-text-inverse)] hover:bg-[var(--bt-accent-primary-hover)] border border-transparent",
  secondary:
    "bg-[var(--bt-surface-elevated)] text-[var(--bt-text-primary)] border border-[var(--bt-border-default)] hover:bg-[var(--bt-surface-hover)] hover:border-[var(--bt-border-strong)]",
  ghost:
    "bg-transparent text-[var(--bt-text-secondary)] border border-transparent hover:bg-[var(--bt-surface-elevated)] hover:text-[var(--bt-text-primary)]",
  danger:
    "bg-[var(--bt-status-critical-bg)] text-[var(--bt-status-critical)] border border-[var(--bt-status-critical)]/40 hover:bg-[var(--bt-status-critical)]/20",
};

const BUTTON_SIZES: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-xs gap-1.5 rounded-[var(--bt-radius-md)]",
  md: "h-9 px-4 text-sm gap-2 rounded-[var(--bt-radius-md)]",
  lg: "h-11 px-5 text-sm gap-2 rounded-[var(--bt-radius-lg)]",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
}

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  disabled,
  className,
  type = "button",
  children,
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cn(
        "inline-flex items-center justify-center font-medium transition-colors duration-[var(--bt-motion-fast)] disabled:cursor-not-allowed disabled:opacity-50",
        BUTTON_VARIANTS[variant],
        BUTTON_SIZES[size],
        className,
      )}
      {...props}
    >
      {loading ? (
        <span
          aria-hidden="true"
          className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"
        />
      ) : null}
      {children}
    </button>
  );
}

export interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  label: string;
  variant?: ButtonVariant;
  size?: ButtonSize;
}

const ICON_BUTTON_SIZES: Record<ButtonSize, string> = {
  sm: "h-8 w-8 rounded-[var(--bt-radius-md)]",
  md: "h-9 w-9 rounded-[var(--bt-radius-md)]",
  lg: "h-11 w-11 rounded-[var(--bt-radius-lg)]",
};

export function IconButton({
  label,
  variant = "ghost",
  size = "md",
  type = "button",
  className,
  children,
  ...props
}: IconButtonProps) {
  return (
    <button
      type={type}
      aria-label={label}
      title={label}
      className={cn(
        "inline-flex items-center justify-center transition-colors duration-[var(--bt-motion-fast)] disabled:cursor-not-allowed disabled:opacity-50",
        BUTTON_VARIANTS[variant],
        ICON_BUTTON_SIZES[size],
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
}

const FIELD_BASE =
  "w-full rounded-[var(--bt-radius-md)] border border-[var(--bt-border-default)] bg-[var(--bt-bg-secondary)] px-3 py-2 text-sm text-[var(--bt-text-primary)] placeholder:text-[var(--bt-text-muted)] transition-colors duration-[var(--bt-motion-fast)] hover:border-[var(--bt-border-strong)] focus:border-[var(--bt-accent-primary)] disabled:cursor-not-allowed disabled:opacity-50";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  monospace?: boolean;
  invalid?: boolean;
}

export function Input({
  monospace = false,
  invalid = false,
  className,
  ...props
}: InputProps) {
  return (
    <input
      aria-invalid={invalid || undefined}
      className={cn(
        FIELD_BASE,
        "h-9",
        monospace && "font-mono text-[13px]",
        invalid && "border-[var(--bt-status-critical)]",
        className,
      )}
      {...props}
    />
  );
}

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  invalid?: boolean;
}

export function Textarea({ invalid = false, className, ...props }: TextareaProps) {
  return (
    <textarea
      aria-invalid={invalid || undefined}
      className={cn(
        FIELD_BASE,
        "min-h-[88px] resize-y",
        invalid && "border-[var(--bt-status-critical)]",
        className,
      )}
      {...props}
    />
  );
}

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  invalid?: boolean;
}

export function Select({ invalid = false, className, children, ...props }: SelectProps) {
  return (
    <select
      aria-invalid={invalid || undefined}
      className={cn(
        FIELD_BASE,
        "h-9 pr-8",
        invalid && "border-[var(--bt-status-critical)]",
        className,
      )}
      {...props}
    >
      {children}
    </select>
  );
}

export interface CheckboxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "type"> {
  label?: ReactNode;
}

export function Checkbox({ label, id, className, ...props }: CheckboxProps) {
  return (
    <label
      htmlFor={id}
      className={cn(
        "inline-flex cursor-pointer items-center gap-2 text-sm text-[var(--bt-text-secondary)]",
        props.disabled && "cursor-not-allowed opacity-50",
        className,
      )}
    >
      <input
        id={id}
        type="checkbox"
        className="h-4 w-4 rounded-[var(--bt-radius-sm)] border border-[var(--bt-border-strong)] bg-[var(--bt-bg-secondary)] accent-[var(--bt-accent-primary)]"
        {...props}
      />
      {label ? <span>{label}</span> : null}
    </label>
  );
}

export interface SwitchProps {
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  label: string;
  disabled?: boolean;
  className?: string;
}

export function Switch({
  checked,
  onCheckedChange,
  label,
  disabled = false,
  className,
}: SwitchProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onCheckedChange(!checked)}
      className={cn(
        "relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors duration-[var(--bt-motion-fast)] disabled:cursor-not-allowed disabled:opacity-50",
        checked
          ? "border-[var(--bt-accent-primary)] bg-[var(--bt-accent-primary)]/25"
          : "border-[var(--bt-border-strong)] bg-[var(--bt-bg-secondary)]",
        className,
      )}
    >
      <span
        aria-hidden="true"
        className={cn(
          "inline-block h-3.5 w-3.5 rounded-full transition-transform duration-[var(--bt-motion-fast)]",
          checked
            ? "translate-x-4 bg-[var(--bt-accent-primary)]"
            : "translate-x-0.5 bg-[var(--bt-text-muted)]",
        )}
      />
    </button>
  );
}

export type BadgeTone = "neutral" | "accent" | "success" | "warning" | "critical" | "info";

const BADGE_TONES: Record<BadgeTone, string> = {
  neutral:
    "bg-[var(--bt-surface-elevated)] text-[var(--bt-text-secondary)] border-[var(--bt-border-default)]",
  accent:
    "bg-[var(--bt-accent-primary-muted)] text-[var(--bt-accent-primary)] border-[var(--bt-accent-primary)]/30",
  success:
    "bg-[var(--bt-status-success-bg)] text-[var(--bt-status-success)] border-[var(--bt-status-success)]/30",
  warning:
    "bg-[var(--bt-status-warning-bg)] text-[var(--bt-status-warning)] border-[var(--bt-status-warning)]/30",
  critical:
    "bg-[var(--bt-status-critical-bg)] text-[var(--bt-status-critical)] border-[var(--bt-status-critical)]/30",
  info:
    "bg-[var(--bt-status-info-bg)] text-[var(--bt-status-info)] border-[var(--bt-status-info)]/30",
};

export interface BadgeProps {
  tone?: BadgeTone;
  children: ReactNode;
  className?: string;
}

export function Badge({ tone = "neutral", children, className }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-[var(--bt-radius-full)] border px-2 py-0.5 text-[11px] font-medium tracking-wide",
        BADGE_TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

export interface AvatarProps {
  initials: string;
  label: string;
  size?: "sm" | "md" | "lg";
  className?: string;
}

const AVATAR_SIZES = {
  sm: "h-7 w-7 text-[11px]",
  md: "h-9 w-9 text-xs",
  lg: "h-11 w-11 text-sm",
};

export function Avatar({ initials, label, size = "md", className }: AvatarProps) {
  return (
    <span
      role="img"
      aria-label={label}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full border border-[var(--bt-border-strong)] bg-[var(--bt-surface-overlay)] font-mono font-semibold text-[var(--bt-text-primary)]",
        AVATAR_SIZES[size],
        className,
      )}
    >
      {initials.slice(0, 2).toUpperCase()}
    </span>
  );
}

export interface DividerProps {
  orientation?: "horizontal" | "vertical";
  className?: string;
}

export function Divider({ orientation = "horizontal", className }: DividerProps) {
  return (
    <div
      role="separator"
      aria-orientation={orientation}
      className={cn(
        "bg-[var(--bt-border-subtle)]",
        orientation === "horizontal" ? "h-px w-full" : "h-full w-px",
        className,
      )}
    />
  );
}
