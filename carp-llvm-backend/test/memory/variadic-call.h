#ifndef METACARP_TEST_VARIADIC_CALL_H
#define METACARP_TEST_VARIADIC_CALL_H
#include <stdarg.h>

double variadic_sum(int count, ...) {
  va_list values;
  double sum = 0;
  va_start(values, count);
  for (int i = 0; i < count; i++) sum += va_arg(values, double);
  va_end(values);
  return sum;
}

long variadic_weigh(long weight, int count, ...) {
  va_list values;
  long sum = 0;
  va_start(values, count);
  for (int i = 0; i < count; i++) sum += va_arg(values, int);
  va_end(values);
  return weight * sum;
}

void variadic_store(int* target, ...) {
  va_list values;
  va_start(values, target);
  *target = va_arg(values, int);
  va_end(values);
}

int variadic_not(int value) { return value; }

#define variadic_alias variadic_sum
#define VARIADIC_MACRO(value) ((value) + 1)
#endif
