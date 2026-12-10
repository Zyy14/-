interface SkeletonProps {
  className?: string;
  width?: string;
  height?: string;
}

export function Skeleton({ className = "", width, height }: SkeletonProps) {
  return (
    <span
      className={`skeleton ${className}`}
      style={{ width, height }}
      aria-hidden="true"
    />
  );
}

export function TableSkeleton({ columns = 8 }: { columns?: number }) {
  return (
    <div className="table-skeleton" aria-label="正在加载数据" role="status">
      {Array.from({ length: 8 }).map((_, rowIndex) => (
        <div className="table-skeleton__row" key={rowIndex}>
          {Array.from({ length: columns }).map((__, cellIndex) => (
            <div className="table-skeleton__cell" key={cellIndex}>
              <Skeleton
                width={`${Math.max(38, 92 - ((rowIndex + cellIndex) % 4) * 14)}%`}
                height="12px"
              />
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}
