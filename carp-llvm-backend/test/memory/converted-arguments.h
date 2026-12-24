#ifndef METACARP_TEST_CONVERTED_ARGUMENTS_H
#define METACARP_TEST_CONVERTED_ARGUMENTS_H
#include <stdbool.h>
#include <stdint.h>

/* noinline, because the callers have to pass what the abi asks for */
#define CONVERTED __attribute__((noinline))

typedef enum { CONVERTED_OFF, CONVERTED_ON = 7 } converted_mode;

CONVERTED long converted_long(long x) { return x; }
CONVERTED unsigned long converted_ulong(unsigned long x) { return x; }
CONVERTED int converted_int(int x) { return x; }
CONVERTED unsigned converted_unsigned(unsigned x) { return x; }
CONVERTED short converted_short(short x) { return x; }
CONVERTED int8_t converted_int8(int8_t x) { return x; }
CONVERTED bool converted_bool(bool x) { return x; }
CONVERTED char converted_char(char x) { return x; }
CONVERTED double converted_double(double x) { return x; }
CONVERTED float converted_float(float x) { return x; }
CONVERTED converted_mode converted_enum(converted_mode x) { return x; }

CONVERTED long converted_mixed(double a, long b, const void* c, float d,
                               short e) {
  return (long)(a * 10000 + b * 1000 + *(const int*)c * 100 + d * 10 + e);
}

CONVERTED int converted_negative(void) { return -7; }
CONVERTED unsigned converted_large(void) { return 4000000000u; }

/* without a prototype, and a function that is a macro too */
CONVERTED int converted_old() { return 3; }
CONVERTED long converted_both(long x) { return x; }
#define converted_both(x) (converted_both)((x) + 100)

int converted_calls = 0;
CONVERTED int converted_count(long by) { return converted_calls += (int)by; }

/* these have the registered types, and rely on callers to extend */
CONVERTED int converted_from_int8(int8_t x) { return x; }
CONVERTED int converted_from_int16(int16_t x) { return x; }
CONVERTED int converted_from_byte(uint8_t x) { return x; }
CONVERTED int converted_from_uint16(uint16_t x) { return x; }
CONVERTED int converted_from_bool(bool x) { return x; }
CONVERTED int converted_from_char(char x) { return x; }
#endif
