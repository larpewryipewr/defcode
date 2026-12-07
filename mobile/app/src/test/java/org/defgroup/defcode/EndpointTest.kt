package org.defgroup.defcode

import org.junit.Assert.assertEquals
import org.junit.Test

class EndpointTest {
    @Test fun normalizesTrailingSlash() {
        assertEquals("https://example.com/v1", endpoint(" https://example.com/v1/ "))
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsCredentialsInUrl() {
        endpoint("https://secret@example.com/v1")
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsCleartextNetwork() {
        endpoint("http://example.com")
    }
}
