"use client";
import { useState, useEffect, useMemo } from "react";
import Link from "next/link";
import { Heart } from "lucide-react";
import { useRouter } from "next/navigation";
import { db, auth } from "@/firebase";
import { reportCoffeeFunnel } from "@/lib/reportCoffeeFunnel";
import { TrackedExternalLink } from "@/components/CoffeeFunnelActions";
import { StorePaymentBadge } from "@/components/StorePaymentBadge";
import { collection, setDoc, deleteDoc, doc, getDocs } from "firebase/firestore";
import { onAuthStateChanged, User } from "firebase/auth";
import BeanDetailModal from "../components/BeanDetailModal";
import { useCustomAlert } from "../components/CustomAlert";
import FilterDropdown from "../components/FilterDropdown";
import { normalizeRoastLevel, getRoastDisplayText } from "../../src/utils/roastMapping";
import { getOriginFlag, STANDARD_ORIGINS } from "../../src/utils/originMapping";
import { BEAN_FLAVOR_GROUPS, matchesBeanFlavor, type BeanFlavorGroup, type BeanTaste } from "@/utils/beanTaste";

type Bean = {
  id?: string;
  name: string | any;
  flavor: string | string[] | any;
  taste: BeanTaste;
  price: string | number | any;
  image: string | any;
  desc?: string | any;
  roast?: string | any;
  brand?: string | any;
  link?: string | any;
  category?: string | any;
  createdAt?: string | any;
  lastUpdated?: string | any;
};

// Bean Card Component
function BeanCard({ bean, onToggleWishlist, isWishlisted, onCardClick, inCompare, onToggleCompare }: {
  bean: Bean;
  onToggleWishlist: (beanId: string) => void;
  isWishlisted: boolean;
  onCardClick: (bean: Bean) => void;
  inCompare: boolean;
  onToggleCompare: (bean: Bean) => void;
}) {
  const formatPrice = (price: string | number | any) => {
    if (!price) return "가격 문의";
    const priceStr = String(price);
    if (priceStr.includes("원")) return priceStr;
    return `${priceStr}원`;
  };

  return (
    <div 
      className="card-coffee kc-bean-card p-4 card-hover h-full flex flex-col cursor-pointer"
      onClick={() => onCardClick(bean)}
    >
      <div className="relative mb-3 kc-bean-image-wrap">
        <img
          src={bean.image || "https://images.unsplash.com/photo-1559056199-641a0ac8b55e?w=300&h=200&fit=crop"}
          alt={bean.name}
          className="w-full h-44 rounded-xl object-cover bg-[var(--kc-raised)] kc-bean-image"
          loading="lazy"
        />
        <button
          onClick={(e) => {
            e.stopPropagation();
            onToggleWishlist(bean.id || bean.name);
          }}
          type="button"
          aria-label={`${bean.name} ${isWishlisted ? "찜 해제" : "찜하기"}`}
          className="absolute top-2 right-2 kc-bean-favorite w-11 h-11 bg-coffee-medium border border-[var(--kc-line)] rounded-full flex items-center justify-center text-coffee-dark hover:scale-110 transition-transform shadow-lg"
        >
          <span className="text-sm">
            <Heart size={18} aria-hidden="true" className={isWishlisted ? "fill-[var(--kc-danger)] text-[var(--kc-danger)]" : "text-coffee-latte"} />
          </span>
        </button>
        <div className="absolute top-2 left-2">
          <span className="text-2xl" title={bean.taste.origin ?? undefined}>{bean.taste.origin ? getOriginFlag(bean.taste.origin) : "🌍"}</span>
        </div>
      </div>
      
      <div className="flex-1 flex flex-col">
        {/* 제목을 상세 링크로 둔다. 크롤러가 상세 페이지를 발견하는 경로이고,
            sitemap만으로는 내부 링크가 없어 색인 우선순위가 낮게 잡힌다. */}
        <h3 className="font-semibold text-coffee-light mb-1 line-clamp-1">
          {bean.id ? (
            <Link
              href={`/beans/${encodeURIComponent(bean.id)}`}
              onClick={(e: React.MouseEvent) => e.stopPropagation()}
              className="hover:underline"
            >
              {bean.name || '이름 없음'}
            </Link>
          ) : (
            bean.name || '이름 없음'
          )}
        </h3>
        
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <p className="text-sm text-coffee-latte">
            {bean.brand && `${bean.brand} • `}{formatPrice(bean.price)}
          </p>
          <StorePaymentBadge storeUrl={bean.link} />
        </div>
        
        {/* Flavor Tags */}
        <div className="flex flex-wrap gap-1 mb-2">
          {bean.taste.processing && <span className="flavor-tag text-xs">{bean.taste.processing}</span>}
          {bean.flavor && (
            <span className="flavor-tag text-xs">
              {Array.isArray(bean.flavor) ? bean.flavor.join(', ') : bean.flavor}
            </span>
          )}
          {bean.roast && (
            <span className="flavor-tag text-xs">
              {(() => {
                const normalizedRoast = normalizeRoastLevel(bean.roast);
                return normalizedRoast ? getRoastDisplayText(normalizedRoast) : bean.roast;
              })()} 
            </span>
          )}
        </div>
        
        {/* Description */}
        {bean.desc && (
          <p className="text-xs text-coffee-latte line-clamp-2 mt-auto">
            {typeof bean.desc === 'string' ? bean.desc : String(bean.desc)}
          </p>
        )}

        <div className="mt-3 flex flex-wrap items-center gap-2" onClick={(e) => e.stopPropagation()}>
          {bean.link && (
            <TrackedExternalLink
              event="bean_store_open"
              href={String(bean.link)}
              target="_blank"
              rel="noopener noreferrer"
              className="kc-button kc-button-primary w-full sm:w-auto"
            >
              공식몰에서 구매
            </TrackedExternalLink>
          )}
          <button
            type="button"
            aria-pressed={inCompare}
            onClick={() => onToggleCompare(bean)}
            className="kc-text-link px-1"
          >
            {inCompare ? "비교함 해제" : "비교함 담기"}
          </button>
        </div>
      </div>
    </div>
  );
}

export default function BeanFinderClient({ beans }: { beans: Bean[] }) {
  const router = useRouter();
  const { showAlert, AlertComponent } = useCustomAlert();
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedBrand, setSelectedBrand] = useState<string>("전체");
  const [selectedOrigin, setSelectedOrigin] = useState<string>("전체");
  const [selectedProcessing, setSelectedProcessing] = useState("전체");
  const [selectedFlavors, setSelectedFlavors] = useState<BeanFlavorGroup[]>([]);
  const [selectedRoast, setSelectedRoast] = useState<string>("전체");
  const [user, setUser] = useState<User | null>(null);
  const [wishlist, setWishlist] = useState<string[]>([]);
  const [currentPage, setCurrentPage] = useState(1);
  const [itemsPerPage] = useState(12);
  const [selectedBean, setSelectedBean] = useState<Bean | null>(null);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [compareSort, setCompareSort] = useState<"none" | "priceAsc" | "priceDesc">("none");

  // 동적으로 필터 옵션 생성
  const generateFilterOptions = (field: keyof Bean, label: string) => {
    const safeString = (value: any) => {
      if (!value) return '';
      if (typeof value === 'string') return value;
      if (Array.isArray(value)) return value.join(' ');
      return String(value);
    };

    const counts: { [key: string]: number } = {};
    const uniqueValues = new Set<string>();

    beans.forEach(bean => {
      const value = safeString(bean[field]).trim();
      if (value) {
        // 여러 값이 쉼표나 공백으로 구분되어 있을 수 있음
        const values = value.split(/[,\s]+/).filter(v => v.length > 0);
        values.forEach(v => {
          const cleanValue = v.trim();
          if (cleanValue && cleanValue !== '전체') { // '전체' 중복 방지
            uniqueValues.add(cleanValue);
            counts[cleanValue] = (counts[cleanValue] || 0) + 1;
          }
        });
      }
    });

    const options = [
      { value: "전체", label: "전체", count: beans.length }
    ];

    // 중복 제거된 값들을 정렬하여 추가
    Array.from(uniqueValues)
      .sort()
      .forEach(value => {
        // 이미 존재하는지 한번 더 확인
        if (!options.some(opt => opt.value === value)) {
          options.push({
            value,
            label: value,
            count: counts[value]
          });
        }
      });

    return options;
  };

  // 필터 옵션들
  const brandOptions = generateFilterOptions('brand', '브랜드');
  const originOptions = (() => {
    const counts: { [key: string]: number } = {};
    
    beans.forEach(bean => {
      const { origin } = bean.taste;
      if (origin) {
        counts[origin] = (counts[origin] || 0) + 1;
      }
    });

    return [
      { value: "전체", label: "전체", count: beans.length },
      ...STANDARD_ORIGINS.filter(origin => counts[origin] > 0).map(origin => ({
        value: origin,
        label: `${getOriginFlag(origin)} ${origin}`,
        count: counts[origin]
      }))
    ];
  })();

  const processingOptions = useMemo(() => {
    const counts = new Map<string, number>();
    for (const { taste } of beans) {
      if (taste.processing) counts.set(taste.processing, (counts.get(taste.processing) ?? 0) + 1);
    }
    return [
      { value: "전체", label: "전체", count: beans.length },
      ...Array.from(counts).sort(([a], [b]) => a.localeCompare(b, "ko"))
        .map(([value, count]) => ({ value, label: value, count })),
    ];
  }, [beans]);
  
  const roastOptions = (() => {
    const counts: { [key: string]: number } = {};
    
    beans.forEach(bean => {
      if (bean.roast) {
        const normalizedRoast = normalizeRoastLevel(bean.roast);
        if (normalizedRoast) {
          counts[normalizedRoast] = (counts[normalizedRoast] || 0) + 1;
        }
      }
    });

    return [
      { value: "전체", label: "전체", count: beans.length },
      ...Object.entries(counts).map(([roast, count]) => ({
        value: roast,
        label: getRoastDisplayText(roast as any),
        count
      }))
    ];
  })();

  useEffect(() => {
    const unsubscribe = onAuthStateChanged(auth, setUser);
    return () => unsubscribe();
  }, []);

  useEffect(() => {
    if (!user) {
      setWishlist([]);
      return;
    }
    const fetchWishlist = async () => {
      try {
        const snap = await getDocs(collection(db, `users/${user.uid}/favorites_beans`));
        setWishlist(snap.docs.map(doc => doc.id));
      } catch (error) {
        console.error("원두 위시리스트 로드 실패:", error);
      }
    };
    fetchWishlist();
  }, [user]);

  const toggleWishlist = async (beanId: string) => {
    if (!user) {
      showAlert({
        type: "info",
        title: "찜하려면 로그인이 필요합니다",
        message: "원두 목록은 로그인 없이 볼 수 있습니다. 원두를 저장하려면 보관함에서 Google 로그인 후 다시 원두 찾기를 이용해주세요.",
        confirmText: "로그인하러 가기",
        cancelText: "나중에",
        showCancel: true,
        onConfirm: () => router.push("/my-beans"),
      });
      return;
    }

    try {
      // 컬렉션명은 favorites_beans로 통일한다. 이 파일만 bean_favorites를 쓰고 있었는데,
      // 규칙에 없는 이름이라 찜이 403으로 조용히 실패했고(핸들러가 console.error만 함),
      // 저장됐더라도 보관함(my-beans)은 favorites_beans를 읽어서 안 보였다.
      const ref = doc(db, `users/${user.uid}/favorites_beans`, beanId);
      if (wishlist.includes(beanId)) {
        await deleteDoc(ref);
        setWishlist(wishlist.filter(id => id !== beanId));
      } else {
        await setDoc(ref, { addedAt: new Date() });
        setWishlist([...wishlist, beanId]);
        reportCoffeeFunnel("favorite_saved");
      }
    } catch (error) {
      console.error("원두 위시리스트 업데이트 실패:", error);
      showAlert({
        type: "error",
        title: "찜 저장에 실패했습니다",
        message: "인터넷 연결과 로그인 상태를 확인한 뒤 다시 시도해주세요. 저장되지 않은 항목은 찜한 것으로 표시하지 않습니다.",
        confirmText: "확인",
      });
    }
  };

  // Filter beans based on search and selected filters
  const searchWords = searchTerm.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const filteredBeans = beans.filter(bean => {
    // 안전한 문자열 변환 함수
    const safeString = (value: any) => {
      if (!value) return '';
      if (typeof value === 'string') return value;
      if (Array.isArray(value)) return value.join(' ');
      return String(value);
    };
    
    const searchable = [bean.name, bean.brand, bean.flavor, bean.desc, bean.taste.origin,
      bean.taste.processing, bean.taste.flavorGroups].map(safeString).join(" ").toLowerCase();
    const matchesSearch = searchWords.every((word) => searchable.includes(word));
    
    // 브랜드 필터
    const matchesBrand = selectedBrand === "전체" || 
                        safeString(bean.brand).toLowerCase().includes(selectedBrand.toLowerCase());
    
    const matchesOrigin = selectedOrigin === "전체" || bean.taste.origin === selectedOrigin;
    const matchesProcessing = selectedProcessing === "전체" || bean.taste.processing === selectedProcessing;
    const matchesFlavor = matchesBeanFlavor(bean.taste, selectedFlavors);
    
    // 로스팅 필터
    const matchesRoast = selectedRoast === "전체" || (() => {
      const normalizedRoast = normalizeRoastLevel(bean.roast);
      return normalizedRoast === selectedRoast;
    })();
    
    return matchesSearch && matchesBrand && matchesOrigin && matchesProcessing && matchesFlavor && matchesRoast;
  });

  // Pagination logic
  const totalPages = Math.ceil(filteredBeans.length / itemsPerPage);
  const indexOfLastItem = currentPage * itemsPerPage;
  const indexOfFirstItem = indexOfLastItem - itemsPerPage;
  const currentBeans = filteredBeans.slice(indexOfFirstItem, indexOfLastItem);

  // Reset page when filters change
  useEffect(() => {
    setCurrentPage(1);
  }, [searchTerm, selectedBrand, selectedOrigin, selectedProcessing, selectedFlavors, selectedRoast]);

  // Modal handlers
  const handleCardClick = (bean: Bean) => {
    setSelectedBean(bean);
    setIsModalOpen(true);
  };

  const beanKey = (bean: Bean) => String(bean.id || bean.name);

  const toggleCompare = (bean: Bean) => {
    const id = beanKey(bean);
    setCompareIds((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= 5) return prev;
      return [...prev, id];
    });
  };

  const parsePrice = (value: unknown): number => {
    const s = String(value ?? "");
    const n = Number(s.replace(/[^0-9.]/g, ""));
    return Number.isFinite(n) ? n : 0;
  };

  const compareBeans = useMemo(() => {
    const base = filteredBeans.filter((b) => compareIds.includes(beanKey(b))).slice(0, 5);
    if (compareSort === "none") return base;
    const sorted = [...base].sort((a, b) => parsePrice(a.price) - parsePrice(b.price));
    return compareSort === "priceAsc" ? sorted : sorted.reverse();
  }, [filteredBeans, compareIds, compareSort]);

  const openCompareLinks = () => {
    compareBeans.forEach((b) => {
      if (b.link) window.open(String(b.link), "_blank", "noopener,noreferrer");
    });
  };

  const handleCloseModal = () => {
    setIsModalOpen(false);
    setSelectedBean(null);
  };

  // 필터 초기화
  const resetFilters = () => {
    setSearchTerm("");
    setSelectedBrand("전체");
    setSelectedOrigin("전체");
    setSelectedProcessing("전체");
    setSelectedFlavors([]);
    setSelectedRoast("전체");
    setCurrentPage(1);
  };

  return (
    <>
    <section className="kc-page">
      <nav className="kc-dark-tabs" aria-label="원두 탐색 탭"><Link href="/changes">최근 변동</Link><Link href="/beans" aria-current="page">전체 원두</Link></nav>
      <header className="kc-page-heading"><p className="kc-eyebrow">KINELO COFFEE / DISCOVER</p><h1>취향에 맞는 원두 찾기</h1><p>브랜드와 향미를 비교하고, 마음에 드는 원두를 모아보세요.</p></header>
      
      {/* Search Bar */}
      <div className="search-bar">
        <input
          type="text"
          placeholder="원두명, 브랜드, 향미 검색"
          aria-label="원두명, 브랜드, 향미 검색"
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          className="search-input"
        />
        <svg className="search-icon" fill="currentColor" viewBox="0 0 20 20">
          <path fillRule="evenodd" d="M8 4a4 4 0 100 8 4 4 0 000-8zM2 8a6 6 0 1110.89 3.476l4.817 4.817a1 1 0 01-1.414 1.414l-4.816-4.816A6 6 0 012 8z" clipRule="evenodd" />
        </svg>
      </div>
      
      {/* Filter Dropdowns */}
      <div className="mb-6">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-4">
          <FilterDropdown
            label="브랜드"
            options={brandOptions}
            selectedValue={selectedBrand}
            onSelect={setSelectedBrand}
            placeholder="브랜드 선택"
          />
          <FilterDropdown
            label="원산지"
            options={originOptions}
            selectedValue={selectedOrigin}
            onSelect={setSelectedOrigin}
            placeholder="원산지 선택"
          />
          <FilterDropdown
            label="가공 방식"
            options={processingOptions}
            selectedValue={selectedProcessing}
            onSelect={setSelectedProcessing}
            placeholder="가공 방식 선택"
          />
          <FilterDropdown
            label="로스팅"
            options={roastOptions}
            selectedValue={selectedRoast}
            onSelect={setSelectedRoast}
            placeholder="로스팅 선택"
          />
        </div>

        <fieldset className="mb-3">
          <legend className="mb-2 text-sm font-medium text-coffee-latte">향미 <span className="font-normal kc-caption">(선택한 향 중 하나 이상)</span></legend>
          <div className="flex flex-wrap gap-2">
            {BEAN_FLAVOR_GROUPS.map((group) => {
              const selected = selectedFlavors.includes(group);
              return <button
                key={group}
                type="button"
                aria-pressed={selected}
                className={`min-h-11 rounded-xl border px-3 py-2 text-sm ${selected
                  ? "border-coffee-gold bg-coffee-gold text-coffee-dark font-semibold"
                  : "border-[var(--kc-line-strong)] bg-coffee-medium text-coffee-light hover:border-coffee-gold"}`}
                onClick={() => setSelectedFlavors((previous) => selected
                  ? previous.filter((value) => value !== group)
                  : [...previous, group])}
              >{group}</button>;
            })}
          </div>
        </fieldset>
        
        {/* Filter Reset Button */}
        {(selectedBrand !== "전체" || selectedOrigin !== "전체" || selectedProcessing !== "전체"
          || selectedFlavors.length > 0 || selectedRoast !== "전체" || searchTerm !== "") && (
          <div className="flex justify-end">
            <button
              onClick={resetFilters}
              className="px-4 py-2 text-sm bg-coffee-medium text-coffee-light border border-coffee-gold border-opacity-50 rounded-lg hover:bg-coffee-gold hover:text-coffee-dark transition-colors"
            >
              필터 초기화
            </button>
          </div>
        )}
      </div>

      {compareBeans.length > 0 && (
        <div className="mb-4 bg-coffee-medium rounded-xl border border-coffee-gold/20 p-3">
          <div className="flex items-center justify-between mb-2 gap-2 flex-wrap">
            <div className="text-sm font-semibold text-coffee-light">비교함 ({compareBeans.length}/5)</div>
            <div className="flex items-center gap-2 flex-wrap">
              <select
                value={compareSort}
                onChange={(e) => setCompareSort(e.target.value as "none" | "priceAsc" | "priceDesc")}
                className="text-xs bg-coffee-dark border border-coffee-gold/30 rounded px-2 py-1"
              >
                <option value="none">정렬 없음</option>
                <option value="priceAsc">가격 낮은순</option>
                <option value="priceDesc">가격 높은순</option>
              </select>
              <button
                type="button"
                onClick={openCompareLinks}
                disabled={compareBeans.filter((b) => !!b.link).length === 0}
                className="text-xs px-2 py-1 rounded border border-coffee-gold/30 text-coffee-light disabled:opacity-50"
              >
                선택한 판매처 열기
              </button>
              <button
                type="button"
                onClick={() => setCompareIds([])}
                className="text-xs px-2 py-1 rounded border border-coffee-gold/30 text-coffee-light"
              >
                비우기
              </button>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2">
            {compareBeans.map((b) => (
              <div key={`cmp-${beanKey(b)}`} className="bg-coffee-dark/40 rounded-lg p-2 text-xs border border-coffee-gold/10">
                <div className="font-medium text-coffee-light line-clamp-1">{b.name}</div>
                <div className="opacity-70 line-clamp-1">{b.brand || "-"}</div>
                <div className="mt-1">가격: {b.price || "-"}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Results count */}
      <div className="mb-4 flex justify-between items-center">
        <p className="text-sm text-coffee-latte" role="status">
          총 {filteredBeans.length}개의 원두가 있습니다
        </p>
        {totalPages > 1 && (
          <p className="text-sm text-coffee-latte">
            {currentPage} / {totalPages} 페이지
          </p>
        )}
      </div>

      {/* Bean Cards Grid - Responsive */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 mb-6">
        {currentBeans.length > 0 ? (
          currentBeans.map((bean) => (
            <BeanCard
              key={beanKey(bean)}
              bean={bean}
              onToggleWishlist={toggleWishlist}
              isWishlisted={wishlist.includes(beanKey(bean))}
              onCardClick={handleCardClick}
              inCompare={compareIds.includes(beanKey(bean))}
              onToggleCompare={toggleCompare}
            />
          ))
        ) : (
          <div className="col-span-full empty-state">
            <svg fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M8 4a4 4 0 100 8 4 4 0 000-8zM2 8a6 6 0 1110.89 3.476l4.817 4.817a1 1 0 01-1.414 1.414l-4.816-4.816A6 6 0 012 8z" clipRule="evenodd" />
            </svg>
            <p className="empty-state-title">해당 조건의 원두가 없습니다</p>
            <p className="empty-state-subtitle">다른 검색어나 필터를 시도해보세요</p>
          </div>
        )}
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex justify-center items-center space-x-2 mb-20">
          <button
            onClick={() => setCurrentPage(prev => Math.max(prev - 1, 1))}
            disabled={currentPage === 1}
            className="px-3 py-2 rounded-lg bg-coffee-medium text-coffee-light disabled:opacity-50 disabled:cursor-not-allowed hover:bg-coffee-gold hover:text-coffee-dark transition-colors"
          >
            이전
          </button>
          
          {/* Page Numbers */}
          <div className="flex space-x-1">
            {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
              let pageNumber;
              if (totalPages <= 5) {
                pageNumber = i + 1;
              } else if (currentPage <= 3) {
                pageNumber = i + 1;
              } else if (currentPage >= totalPages - 2) {
                pageNumber = totalPages - 4 + i;
              } else {
                pageNumber = currentPage - 2 + i;
              }
              
              return (
                <button
                  key={pageNumber}
                  onClick={() => setCurrentPage(pageNumber)}
                  className={`px-3 py-2 rounded-lg transition-colors ${
                    currentPage === pageNumber
                      ? 'bg-coffee-gold text-coffee-dark'
                      : 'bg-coffee-medium text-coffee-light hover:bg-coffee-gold hover:text-coffee-dark'
                  }`}
                >
                  {pageNumber}
                </button>
              );
            })}
          </div>
          
          <button
            onClick={() => setCurrentPage(prev => Math.min(prev + 1, totalPages))}
            disabled={currentPage === totalPages}
            className="px-3 py-2 rounded-lg bg-coffee-medium text-coffee-light disabled:opacity-50 disabled:cursor-not-allowed hover:bg-coffee-gold hover:text-coffee-dark transition-colors"
          >
            다음
          </button>
        </div>
      )}

      {/* Bean Detail Modal */}
      <BeanDetailModal
        bean={selectedBean}
        isOpen={isModalOpen}
        onClose={handleCloseModal}
        onToggleWishlist={toggleWishlist}
        isWishlisted={selectedBean ? wishlist.includes(selectedBean.id || selectedBean.name) : false}
      />
    </section>
    <AlertComponent />
    </>
  );
}
