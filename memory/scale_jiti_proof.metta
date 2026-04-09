; --- bulk insert a K x K grid of atoms: (r I J) for I in [1..K], J in [1..K]
(= (addJ $I $J)
   (if (== $J 0)
       done
       (let* (($t (add-atom &self (r $I $J))))
              (addJ $I (- $J 1)))))

(= (addI $I $K)
   (if (== $I 0)
       done
       (let* (($row (addJ $I $K)))
              (addI (- $I 1) $K))))

; --- query patterns to exercise different indexes
(= (q-all)
   (collapse (match &self (r $x $y) (r $x $y))))

(= (q-first $a)
   (collapse (match &self (r $a $y) (r $a $y))))

(= (q-second $b)
   (collapse (match &self (r $x $b) (r $x $b))))

(= (q-both $a $b)
   (collapse (match &self (r $a $b) (r $a $b))))

(= (q-rel $r)
   (collapse (match &self ($r 643 3) ($r 643 3))))

; --- driver: load a K x K grid where each marginal repeats K times, but each pair is unique
(= (indexing-demo $K)
   (let* (($temp (addI $K $K))
          ($all (q-all))
          ($first (q-first 42))
          ($second (q-second 2))
          ($rel (q-rel r))
          ($both (q-both 42 2)))
         (all: (length $all) first: (length $first) second: (length $second) rel: (length $rel) both: (length $both))))

;Just the elements
!(test (indexing-demo 1000)
       (all: 1000000 first: 1000 second: 1000 rel: 1 both: 1))
