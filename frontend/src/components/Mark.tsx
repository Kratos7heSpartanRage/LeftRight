import {
  Baby,
  Dumbbell,
  GraduationCap,
  Laugh,
  Plane,
  Scissors,
  Shirt,
  Smartphone,
  Sofa,
  Sparkles,
  UserRound,
  Utensils,
  Wallet,
  type LucideIcon,
} from "lucide-react";

const SUBJECTS: [RegExp, LucideIcon][] = [
  [/fitness/i, Dumbbell],
  [/campus|student/i, GraduationCap],
  [/comedy/i, Laugh],
  [/grooming/i, Scissors],
  [/tech|gadget/i, Smartphone],
  [/beauty|skin/i, Sparkles],
  [/home|interior/i, Sofa],
  [/food/i, Utensils],
  [/fashion/i, Shirt],
  [/travel/i, Plane],
  [/finance/i, Wallet],
  [/parenting/i, Baby],
];

/** A face for an anonymous creator: their subject, ringed by product fit (outer) and steadiness (inner). */
export function Mark({ name, fit, steady, size = 48, picked }: { name: string; fit: number; steady: number; size?: number; picked: boolean }) {
  const Icon = SUBJECTS.find(([test]) => test.test(name))?.[1] ?? UserRound;
  const ring = (r: number, share: number, colour: string) => (
    <>
      <circle cx="24" cy="24" r={r} fill="none" stroke="#dbe7e5" strokeWidth="3" />
      <circle
        cx="24"
        cy="24"
        r={r}
        fill="none"
        stroke={colour}
        strokeWidth="3"
        strokeLinecap="round"
        pathLength="100"
        strokeDasharray={`${share * 100} 100`}
        transform="rotate(-90 24 24)"
      />
    </>
  );
  return (
    <span className="face" style={{ width: size, height: size }} aria-hidden="true">
      <svg viewBox="0 0 48 48">
        {ring(22, fit, picked ? "#ff6b4a" : "#7d9a9b")}
        {ring(17.5, steady, picked ? "#1f857f" : "#a9bcbd")}
      </svg>
      <Icon size={size * 0.38} />
    </span>
  );
}
