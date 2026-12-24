#ifndef METACARP_TEST_FOREIGN_VALUE_H
#define METACARP_TEST_FOREIGN_VALUE_H
#include <stdarg.h>
#include <stdint.h>

typedef struct {
  int x;
  int y;
} ValuePair;

typedef struct {
  uint64_t first;
  uint8_t middle;
  double last;
} ValueWide;

/* reads its variable arguments as c passes them: a float as a double */
double value_sum(int count, ...) {
  va_list values;
  double sum = 0;
  va_start(values, count);
  for (int i = 0; i < count; i++) sum += va_arg(values, double);
  va_end(values);
  return sum;
}

int value_count(int count, ...) {
  va_list values;
  int sum = 0;
  va_start(values, count);
  for (int i = 0; i < count; i++) sum += va_arg(values, int);
  va_end(values);
  return sum;
}

static double value_kept;
void value_keep(int count, ...) {
  va_list values;
  va_start(values, count);
  value_kept = va_arg(values, double);
  va_end(values);
}
double value_get(void) { return value_kept; }

/* structs in the fixed and in the variable arguments, and as the result */
ValuePair value_shift(ValuePair pair, ...) {
  va_list values;
  va_start(values, pair);
  int by = (int)va_arg(values, double);
  va_end(values);
  return (ValuePair){pair.x + by, pair.y + by};
}
double value_total(int count, ...) {
  va_list values;
  va_start(values, count);
  ValueWide wide = va_arg(values, ValueWide);
  ValuePair pair = va_arg(values, ValuePair);
  double last = va_arg(values, double);
  va_end(values);
  return wide.first + wide.middle + wide.last + pair.x + pair.y + last;
}
ValueWide value_wide(int count, ...) {
  va_list values;
  ValueWide wide = {1, 2, 0};
  va_start(values, count);
  wide.last = va_arg(values, double);
  va_end(values);
  return wide;
}

/* a macro that names a variadic function */
#define VALUE_ALIAS value_sum

/* c calls the function it gets at the type it declares */
double value_apply(double (*f)(int, float), float x) { return f(1, x); }
#endif
