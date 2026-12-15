// SPDX-License-Identifier: GPL-2.0-only
/* Exercise either provider through the public C declaration. */
#include <kunit/test.h>
#include <linux/ioport.h>

static void expect_alignment(struct kunit *test, struct resource *res,
			     unsigned long flags, resource_size_t expected)
{
	res->start = 0x1000;
	res->end = 0x1fff;
	res->flags = flags;
	KUNIT_EXPECT_EQ(test, resource_alignment(res), expected);
}

static void resource_alignment_contract(struct kunit *test)
{
	struct resource res = {};

	expect_alignment(test, &res, 0, 0);
	expect_alignment(test, &res, IORESOURCE_SIZEALIGN, 0x1000);
	expect_alignment(test, &res, IORESOURCE_STARTALIGN, 0x1000);
	expect_alignment(test, &res, IORESOURCE_MEM, 0);
	expect_alignment(test, &res,
			 IORESOURCE_SIZEALIGN | IORESOURCE_STARTALIGN, 0);
	expect_alignment(test, &res, IORESOURCE_SIZEALIGN | IORESOURCE_MEM,
			 0x1000);

	/* Unaligned start, and the inclusive size that follows from it. */
	res.start = 0x1003;
	res.end = 0x1fff;
	res.flags = IORESOURCE_STARTALIGN;
	KUNIT_EXPECT_EQ(test, resource_alignment(&res), 0x1003);
	res.flags = IORESOURCE_SIZEALIGN;
	KUNIT_EXPECT_EQ(test, resource_alignment(&res), 0xffd);

	/* The header computes size without checking for wrap. */
	res.start = 0;
	res.end = ~0ULL;
	KUNIT_EXPECT_EQ(test, resource_alignment(&res), 0);

	res.start = 8;
	res.end = 7;
	KUNIT_EXPECT_EQ(test, resource_alignment(&res), 0);
}

static struct kunit_case resource_alignment_cases[] = {
	KUNIT_CASE(resource_alignment_contract),
	{}
};

static struct kunit_suite resource_alignment_suite = {
	.name = "rlir-resource-alignment",
	.test_cases = resource_alignment_cases,
};

kunit_test_suite(resource_alignment_suite);
