import {
  Activity,
  BadgeCheck,
  BookOpen,
  ChartNoAxesCombined,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  CircleHelp,
  CirclePlay,
  Clock3,
  CloudOff,
  CloudUpload,
  CreditCard,
  Database,
  Download,
  Eye,
  EyeOff,
  FileCheck2,
  FilePlus2,
  FileScan,
  FileText,
  FileWarning,
  Files,
  FolderCheck,
  FolderLock,
  Globe,
  Info,
  KeyRound,
  Languages,
  Layers,
  Layers3,
  LayoutDashboard,
  Leaf,
  LifeBuoy,
  Lightbulb,
  ListFilter,
  LoaderCircle,
  LockKeyhole,
  LogOut,
  Mail,
  MailCheck,
  Menu,
  MoreHorizontal,
  PanelsTopLeft,
  Plus,
  RefreshCw,
  ScanText,
  Search,
  SearchCheck,
  Server,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  TextQuote,
  Trash2,
  TriangleAlert,
  Upload,
  UserRound,
  X,
} from "lucide-react";
const Icons = {
  Activity,
  BadgeCheck,
  BookOpen,
  ChartNoAxesCombined,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  CircleHelp,
  CirclePlay,
  Clock3,
  CloudOff,
  CloudUpload,
  CreditCard,
  Database,
  Download,
  Eye,
  EyeOff,
  FileCheck2,
  FilePlus2,
  FileScan,
  FileText,
  FileWarning,
  Files,
  FolderCheck,
  FolderLock,
  Globe,
  Info,
  KeyRound,
  Languages,
  Layers,
  Layers3,
  LayoutDashboard,
  Leaf,
  LifeBuoy,
  Lightbulb,
  ListFilter,
  LoaderCircle,
  LockKeyhole,
  LogOut,
  Mail,
  MailCheck,
  Menu,
  MoreHorizontal,
  PanelsTopLeft,
  Plus,
  RefreshCw,
  ScanText,
  Search,
  SearchCheck,
  Server,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  TextQuote,
  Trash2,
  TriangleAlert,
  Upload,
  UserRound,
  X,
};

export function Icon({ name, size = 20, strokeWidth = 1.7, ...props }) {
  const Component = Icons[name] || Icons.CircleHelp;
  return (
    <Component
      size={size}
      strokeWidth={strokeWidth}
      aria-hidden="true"
      {...props}
    />
  );
}
export function Button({ children, className = "", variant = "", ...props }) {
  return (
    <button className={`button ${variant} ${className}`} {...props}>
      {children}
    </button>
  );
}
export function PageHeading({ title, description, action, eyebrow }) {
  return (
    <div className="page-heading">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {action && <div className="heading-action">{action}</div>}
    </div>
  );
}
export function Alert({ tone, kind, children, className = "" }) {
  const type = tone || kind || "info";
  return (
    <div
      className={`alert ${type} ${className}`}
      role={type === "error" ? "alert" : "status"}
    >
      <Icon
        name={
          type === "error"
            ? "CircleAlert"
            : type === "success"
              ? "CircleCheck"
              : "Info"
        }
        size={19}
      />
      <div>{children}</div>
    </div>
  );
}
export function Spinner({ label = "Loading…" }) {
  return (
    <div className="loading-state" role="status">
      <span className="spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}
export function Badge({ status, children }) {
  const labels = {
    completed: "Completed",
    running: "Analyzing",
    queued: "Queued",
    failed: "Needs attention",
    exact: "Exact match",
    semantic: "Semantic match",
    original: "Unmatched",
  };
  return (
    <span className={`badge ${status || ""}`}>
      {children || labels[status] || status}
    </span>
  );
}
export function Brand({ compact = false }) {
  return (
    <span className={`brand ${compact ? "compact" : ""}`}>
      <span className="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 40 44" fill="none">
          <path
            d="m15 11 4 20c1 5 6 5 8 0M13 12l9-3"
            stroke="currentColor"
            strokeWidth="2.6"
            strokeLinecap="round"
          />
        </svg>
      </span>
      <span>
        asloob<span className="brand-period">.</span>
      </span>
    </span>
  );
}
