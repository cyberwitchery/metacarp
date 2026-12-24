#ifndef METACARP_TEST_SHARED_FUNCTION_H
#define METACARP_TEST_SHARED_FUNCTION_H
#include <stdarg.h>
#include <stdlib.h>

/* too large to be returned in registers */
typedef struct {
  long first;
  long second;
  long third;
} SharedTriple;

/* small enough for them */
typedef struct {
  int x;
  int y;
} SharedPair;

SharedTriple shared_triple(long first) {
  SharedTriple value = {first, first * 2, first * 3};
  return value;
}
long shared_total(SharedTriple value) {
  return value.first + value.second + value.third;
}

SharedPair shared_pair(int x) {
  SharedPair value = {x, x + 1};
  return value;
}
int shared_sum(SharedPair value) { return value.x + value.y; }
SharedPair shared_map(int (*f)(int), SharedPair value) {
  SharedPair mapped = {f(value.x), f(value.y)};
  return mapped;
}
SharedPair shared_count(int count, ...) {
  va_list values;
  SharedPair value = {count, 0};
  va_start(values, count);
  for (int i = 0; i < count; i++) value.y += va_arg(values, int);
  va_end(values);
  return value;
}

/* a type with an allocation of its own */
static int shared_live = 0;
typedef struct {
  int* number;
  long padding[3];
} SharedOwner;
SharedOwner shared_owner(int number) {
  SharedOwner value = {malloc(sizeof(int)), {0}};
  *value.number = number;
  shared_live++;
  return value;
}
SharedOwner shared_owner_copy(const SharedOwner* value) {
  return shared_owner(*value->number);
}
void shared_owner_delete(SharedOwner value) {
  free(value.number);
  shared_live--;
}
int shared_owner_number(const SharedOwner* value) { return *value->number; }
int shared_owners(void) { return shared_live; }
#endif
