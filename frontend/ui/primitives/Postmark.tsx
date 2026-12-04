import { useId } from "react";

/** The agent's mark on what it wrote and sent you, like a postmark on a letter: who, the day, the
 *  time. Only on things the agent wrote for you (the brief, summaries, drafts), never as decoration. */
export function Postmark({ from, day, time }: { from: string; day: string; time: string }) {
  const arc = useId();
  return (
    <svg aria-hidden viewBox="0 0 92 92" className="h-stamp w-stamp shrink-0 -rotate-6 text-stamp-ink opacity-80" fill="none" stroke="currentColor">
      <circle cx="46" cy="46" r="43" strokeWidth="1.5" />
      <circle cx="46" cy="46" r="32" strokeWidth="1" />
      <path id={arc} d="M 8.5 46 A 37.5 37.5 0 0 1 83.5 46" stroke="none" />
      <text className="font-sans" fontSize="8" letterSpacing="1.4" fill="currentColor" stroke="none" dominantBaseline="middle">
        <textPath href={`#${arc}`} startOffset="50%" textAnchor="middle">{from}</textPath>
      </text>
      <text x="46" y="50" className="font-sans" fontSize="14" fontWeight="600" textAnchor="middle" fill="currentColor" stroke="none">{day}</text>
      <text x="46" y="64" className="font-sans" fontSize="8" textAnchor="middle" fill="currentColor" stroke="none">{time}</text>
    </svg>
  );
}
