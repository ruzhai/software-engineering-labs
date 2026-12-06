/* INJ-01: the only difference is the erroneous limit + 1 guard. */
extern int nondet_int(void);
void __ESBMC_assume(_Bool);
#include <assert.h>
int main(void) {
  int limit = nondet_int(), sold = nondet_int(), qty = nondet_int();
  __ESBMC_assume(limit >= 0 && limit <= 100);
  __ESBMC_assume(sold >= 0 && sold <= limit);
  __ESBMC_assume(qty >= 1 && qty <= 100);
  if (sold + qty <= limit + 1) sold += qty;
  assert(sold >= 0 && sold <= limit);
  return 0;
}
