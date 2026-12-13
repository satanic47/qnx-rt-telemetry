/*
 * qnxpulse_probe.c — Deterministic real-time loop jitter probe for QNX SDP 8.0
 * Sleeps at a fixed period using clock_nanosleep(CLOCK_MONOTONIC) and reports
 * wake-up jitter in nanoseconds to /dev/qnxpulse or stdout JSONL.
 */

#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static uint64_t timespec_to_ns(const struct timespec *ts) {
    return (uint64_t)ts->tv_sec * 1000000000ULL + (uint64_t)ts->tv_nsec;
}

int main(int argc, char **argv) {
    uint32_t period_us = 1000;
    uint32_t samples = 50;
    const char *task_name = "rt_control_loop";

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--period-us") == 0 && i + 1 < argc) {
            period_us = (uint32_t)atoi(argv[++i]);
        } else if (strcmp(argv[i], "--samples") == 0 && i + 1 < argc) {
            samples = (uint32_t)atoi(argv[++i]);
        } else if (strcmp(argv[i], "--task") == 0 && i + 1 < argc) {
            task_name = argv[++i];
        }
    }

    uint64_t period_ns = (uint64_t)period_us * 1000ULL;
    struct timespec next_wake;
    clock_gettime(CLOCK_MONOTONIC, &next_wake);
    uint64_t expected_ns = timespec_to_ns(&next_wake);

    for (uint32_t seq = 1; seq <= samples; seq++) {
        expected_ns += period_ns;
        next_wake.tv_sec = (time_t)(expected_ns / 1000000000ULL);
        next_wake.tv_nsec = (long)(expected_ns % 1000000000ULL);

#ifdef __QNXNTO__
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next_wake, NULL);
#endif
        struct timespec actual;
        clock_gettime(CLOCK_MONOTONIC, &actual);
        uint64_t actual_ns = timespec_to_ns(&actual);
        int64_t jitter_ns = (int64_t)actual_ns - (int64_t)expected_ns;
        uint8_t missed = jitter_ns > (int64_t)(period_ns / 2) ? 1 : 0;

        printf(
            "{\"seq\":%u,\"ts_ns\":%llu,\"jitter_ns\":%lld,\"period_us\":%u,\"missed\":%u,\"task\":\"%s\"}\n",
            seq,
            (unsigned long long)actual_ns,
            (long long)jitter_ns,
            period_us,
            (unsigned)missed,
            task_name
        );
    }

    return 0;
}
